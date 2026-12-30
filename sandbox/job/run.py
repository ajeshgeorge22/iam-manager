"""Runs inside the throwaway container. Reads files as JSON on stdin, runs one fixed template, prints one JSON result."""

import json
import re
import subprocess
import sys
from pathlib import Path

WORK = Path("/work/job")
INVARIANTS = Path("/opt/invariants")
CAPABILITIES = "--capabilities=/opt/capabilities.json"


def run(*command: str, cwd: Path = WORK) -> tuple[int, str, str]:
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=100)
    return done.returncode, done.stdout, done.stderr


def result(status: str, details: list[dict] | None = None, output: str = "") -> dict:
    details = details or []
    return {"status": status, "passed": sum(d.get("passed", False) for d in details), "failed": sum(not d.get("passed", True) for d in details), "details": details, "output": output[-3000:]}


def policy() -> dict:
    rego = [p for p in WORK.rglob("*") if p.is_file()]
    if len(rego) != 1 or not re.search(r"^package retail\.authz\s*$", rego[0].read_text(), re.M):
        return result("failed", output="expected exactly one file with: package retail.authz")
    code, _, error = run("opa", "check", "--strict", CAPABILITIES, str(rego[0]))
    if code:
        return result("failed", output=error)
    expected = {n for f in INVARIANTS.glob("*_test.rego") for n in re.findall(r"^(test_\w+)", f.read_text(), re.M)}
    _, out, error = run("opa", "test", "--format=json", CAPABILITIES, str(rego[0]), str(INVARIANTS))
    try:
        found = {t["name"]: not t.get("fail", False) and not t.get("error") for t in json.loads(out) if t["package"] == "data.invariants_test"}
    except (ValueError, KeyError, TypeError):
        return result("failed", output=error or out)
    # A test that did not run counts as failed, never as passed.
    details = [{"name": n, "passed": found.get(n, False)} for n in sorted(expected)]
    return result("passed" if all(d["passed"] for d in details) else "failed", details)


def evaluate() -> dict:
    code, out, error = run("opa", "eval", CAPABILITIES, "--format=json", "--data=authz.rego", "--input=input.json", "data.retail.authz.decision")
    if code:
        return result("failed", output=error or out)
    value = json.loads(out)["result"][0]["expressions"][0]["value"]
    return result("passed", [{"name": "decision", "passed": True, "allow": value["allow"] is True, "reasons": value["reasons"]}])


def python() -> dict:
    code, out, error = run(sys.executable, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", "--tb=short")
    details = [{"name": m[1], "passed": m[0] == "PASSED"} for m in re.findall(r"^(PASSED|FAILED|ERROR) (\S+)", out, re.M)]
    ok = code == 0 and bool(details) and all(d["passed"] for d in details)
    return result("passed" if ok else "failed", details, "" if ok else out + error)


def terraform() -> dict:
    details, output = [], ""
    for name, command in (("format", ("fmt", "-check", "-diff")), ("init without network", ("init", "-backend=false", "-input=false", "-no-color")), ("validate", ("validate", "-no-color"))):
        code, out, error = run("terraform", *command)
        details.append({"name": name, "passed": code == 0})
        if code:
            output += out + error
    return result("passed" if all(d["passed"] for d in details) else "failed", details, output)


TEMPLATES = {"policy": policy, "evaluate": evaluate, "python": python, "terraform": terraform}


def main() -> None:
    job = json.load(sys.stdin)
    WORK.mkdir(parents=True)
    for item in job["files"]:
        target = (WORK / item["path"]).resolve()
        if not target.is_relative_to(WORK):
            raise SystemExit("unsafe path")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(item["content"])
    try:
        answer = TEMPLATES[job["template"]]()
    except subprocess.TimeoutExpired:
        answer = result("failed", output="time limit reached")
    print(json.dumps(answer))


main()
