"""Response times under load, on the running platform. About 30 seconds. Results depend on the machine."""

import asyncio
import os
import statistics
import sys
import time

import httpx

from tests.platform_client import API, Person

# Each person may make 300 calls a minute. Four people share 224 calls for each address, which stays below that.
READS = ["/dashboard/summary", "/architecture/requests", "/approvals", "/policies", "/agents/registry"]
OPA = os.environ.get("OPA_URL", "http://opa:8181")
QUESTION = {"input": {"subject": {"type": "user", "id": "u1", "tenant": "northstar", "roles": ["store_associate"], "store": "0412", "region": "west"},
                      "action": "inventory.read", "resource": {"type": "inventory", "tenant": "northstar", "store": "0412", "region": "west"}, "context": {}}}


async def measure(name: str, limit_ms: float, users: int, calls: int, call) -> bool:
    times: list[float] = []
    errors = 0

    async def user(n: int) -> None:
        nonlocal errors
        for _ in range(calls // users):
            started = time.perf_counter()
            reply = await call(n)
            times.append((time.perf_counter() - started) * 1000)
            errors += reply.status_code != 200

    await asyncio.gather(*(user(n) for n in range(users)))
    cuts = statistics.quantiles(times, n=100)
    good = cuts[94] < limit_ms and not errors
    print(f"{'pass' if good else 'FAIL'}  {name}: {len(times)} calls, {users} at once, median {statistics.median(times):.1f} ms, p95 {cuts[94]:.1f} ms (limit {limit_ms:.0f}), p99 {cuts[98]:.1f} ms, {errors} errors", flush=True)
    return good


async def main() -> int:
    tokens = [Person(n).token for n in ("maya", "daniel", "rosa", "ines")]
    limits = httpx.Limits(max_connections=50)
    results = []
    async with httpx.AsyncClient(timeout=30, limits=limits) as http:
        for path in READS:
            results.append(await measure(f"GET {path}", 300, 8, 224, lambda n, p=path: http.get(f"{API}/api/v1{p}", headers={"Authorization": f"Bearer {tokens[n % 4]}"})))
        results.append(await measure("OPA decision", 20, 4, 1200, lambda _: http.post(f"{OPA}/v1/data/retail/authz/decision", json=QUESTION)))
        inside = [(await http.post(f"{OPA}/v1/data/retail/authz/decision?metrics=true", json=QUESTION)).json()["metrics"]["timer_server_handler_ns"] / 1e6 for _ in range(200)]
        print(f"info  OPA's own time for one decision: median {statistics.median(inside):.2f} ms, p95 {statistics.quantiles(inside, n=100)[94]:.2f} ms")
    return not all(results)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
