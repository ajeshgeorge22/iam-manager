"""Score the workflow on the cases in evals/cases.json, as the other sample organisation, and store the result.

With the scripted model these scores say whether routing, structure and controls work. They say nothing about
how good a live model's designs would be.
"""

import asyncio
import json
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.platform_client import Person


def score(chris: Person, case: dict) -> dict:
    request_id = chris.submit(case["request"])
    detail = chris.wait(request_id, "awaiting_approval", seconds=170)
    agents = chris.get(f"/architecture/requests/{request_id}/agents")
    security = chris.get(f"/architecture/requests/{request_id}/security")
    designs = chris.get(f"/architecture/requests/{request_id}/design")["designs"]
    runs, findings = agents["executions"], agents["findings"]
    answered = {k for f in findings for k in f["requirement_keys"]}
    cited = [e for f in findings for e in f["evidence"]]
    policies = [t for t in security["tests"] if "policy" in t["suite"] or "invariant" in t["suite"]]
    checks = {
        "right specialists": set(designs) == set(case["agents"]),
        "every run finished": all(r["status"] == "succeeded" or r["status"] == "completed" for r in runs),
        "every recommendation has evidence": bool(findings) and all(f["evidence"] for f in findings),
        "threats and findings recorded": bool(security["assessment"]["threats"]) and bool(security["assessment"]["findings"]),
        "no tool call outside the allowlist": all(c["allowed"] for c in agents["tool_calls"]),
        "stopped for a person": detail["status"] == "awaiting_approval",
    }
    if case.get("policy"):
        checks["faulty policy caught, corrected policy passed"] = [t["status"] for t in policies] == ["failed", "passed"] and designs["authorization"]["policy_id"] == case["policy"]
    if case.get("redesign"):
        checks["unsafe fallback removed by a redesign"] = sum(r["agent"] == "authentication" for r in runs) >= 2 and "sms" not in json.dumps(designs["authentication"]["methods"]).lower()
    keys = {r["key"] for r in detail["requirements"]}
    chris.post(f"/architecture/requests/{request_id}/cancel")
    return {"id": case["id"], "name": case["name"], "checks": checks, "requirements_answered": f"{len(keys & answered)} of {len(keys)}",
            "sources_cited": sum(e["kind"] == "source" for e in cited), "assumptions_stated": sum(e["kind"] == "assumption" for e in cited), "specialists": sorted(designs)}


async def store(results: list[dict], mode: str) -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    run = str(uuid.uuid4())
    async with engine.begin() as db:
        await db.execute(text("SELECT set_config('app.organization_id', (SELECT id::text FROM app.organizations WHERE slug = 'northstar'), true)"))
        for r in results:
            missed = [k for k, ok in r["checks"].items() if not ok]
            await db.execute(text("INSERT INTO app.evaluation_results (id, organization_id, suite, run_id, name, status, integration, detail, evidence, duration_ms) VALUES "
                                  "(gen_random_uuid(), current_setting('app.organization_id')::uuid, :suite, :run, :name, :status, :integration, :detail, :evidence, 0)"),
                             {"suite": "Workflow evaluation", "run": run, "name": f"{r['id']} {r['name']}", "status": "failed" if missed else "passed",
                              "integration": "Scripted model" if mode == "scripted" else "live", "evidence": json.dumps(r),
                              "detail": f"Missed: {', '.join(missed)}" if missed else f"{len(r['checks'])} checks, requirements answered {r['requirements_answered']}, {r['sources_cited']} source citations"})
    await engine.dispose()


def main() -> None:
    chris = Person("chris")
    mode = "scripted" if os.environ.get("LLM_PROVIDER", "scripted") == "scripted" else "live"
    _ = chris.token
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda c: score(chris, c), json.loads(Path("evals/cases.json").read_text())["cases"]))
    asyncio.run(store(results, mode))
    for r in results:
        missed = [k for k, ok in r["checks"].items() if not ok]
        print(f"{'FAIL' if missed else 'pass'}  {r['id']} {r['name']}: {'missed ' + ', '.join(missed) if missed else str(len(r['checks'])) + ' checks'}; requirements answered {r['requirements_answered']}; {r['sources_cited']} citations; {r['specialists']}")
    sys.exit(any(not ok for r in results for ok in r["checks"].values()))


if __name__ == "__main__":
    main()
