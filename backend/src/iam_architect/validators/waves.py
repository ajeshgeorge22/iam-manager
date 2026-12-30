from typing import Any


def order_waves(applications: list[dict[str, Any]]) -> list[list[str]]:
    """Group applications so that each one follows everything it depends on."""
    known = {a["name"] for a in applications}
    remaining = {a["name"]: set(a["depends_on"]) & known for a in applications}
    waves: list[list[str]] = []
    while remaining:
        ready = sorted(name for name, needs in remaining.items() if not needs & remaining.keys())
        if not ready:
            raise ValueError(f"applications depend on each other: {', '.join(sorted(remaining))}")
        waves.append(ready)
        for name in ready:
            del remaining[name]
    return waves
