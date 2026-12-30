"""Scan the images that this project ships for known weaknesses of high and critical severity.

  python scripts/scan_images.py           images that are already built
  python scripts/scan_images.py --build   build them first

It fails when a fix exists. Weaknesses without a fix are counted and shown, because nothing can be done about them yet.
Accepted exceptions, with a reason and an end date, are in .trivyignore.yaml.
"""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from cluster import BUILDS, ROOT, VERSION, docker

TRIVY = "aquasec/trivy:0.77.0"


def scan(name: str) -> tuple[str, list[dict]]:
    # The cache is filled once below; "--skip-db-update" lets the scans run side by side.
    out = docker("run", "--rm", "-v", "/var/run/docker.sock:/var/run/docker.sock", "-v", "iam-trivy-cache:/root/.cache", "-v", f"{ROOT / '.trivyignore.yaml'}:/ignore.yaml:ro", TRIVY, "image", "-q", "--cache-backend=memory",
                 "--skip-db-update", "--scanners", "vuln", "--severity", "HIGH,CRITICAL", "--ignorefile", "/ignore.yaml", "--format", "json", f"iam-architect/{name}:{VERSION}", quiet=True)
    return name, [v for r in json.loads(out).get("Results", []) for v in r.get("Vulnerabilities") or []]


def main() -> None:
    if "--build" in sys.argv:
        for name, args in BUILDS.items():
            subprocess.run(["docker", "build", "-q", "-t", f"iam-architect/{name}:{VERSION}", *args], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    docker("run", "--rm", "-v", "iam-trivy-cache:/root/.cache", TRIVY, "image", "-q", "--download-db-only", quiet=True)
    bad = 0
    with ThreadPoolExecutor(2) as pool:
        for name, found in pool.map(scan, BUILDS):
            fixable = [v for v in found if v.get("FixedVersion")]
            bad += len(fixable)
            print(f"{'FAIL' if fixable else 'pass'}  {name}: {len(fixable)} with a fix, {len(found) - len(fixable)} without one yet")
            for v in fixable:
                print(f"        {v['VulnerabilityID']} {v['Severity']} {v['PkgName']} {v['InstalledVersion']} -> {v['FixedVersion']}")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
