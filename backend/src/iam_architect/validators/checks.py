"""Checks on agent output that need no judgement, so code makes them."""

import re
from typing import Any

from iam_architect.schemas.designs import AgentOutput, IAMModernizationPlan
from iam_architect.validators.waves import order_waves

_DIAGRAM_START = re.compile(r"^(flowchart|graph|sequenceDiagram|stateDiagram-v2|erDiagram|gantt)\b")
_DIAGRAM_UNSAFE = re.compile(r"%%\{|<\s*(script|iframe|img|a)\b|javascript:|^\s*(click|link|links)\s", re.I | re.M)


def diagram_problems(name: str, source: str) -> list[str]:
    problems = []
    if not _DIAGRAM_START.match(source):
        problems.append(f"diagram {name}: unknown diagram type")
    if _DIAGRAM_UNSAFE.search(source):
        problems.append(f"diagram {name}: links, scripts and directives are not allowed")
    if len(source) > 10_000:
        problems.append(f"diagram {name}: too long")
    return problems


def output_problems(output: AgentOutput, source_ids: set[str], requirement_keys: set[str]) -> list[str]:
    problems: list[str] = []
    for item in output.recommendations:
        for evidence in item.evidence:
            if evidence.kind == "source" and evidence.source_id not in source_ids:
                problems.append(f"{item.key} cites {evidence.source_id!r}, which was not among the supplied sources")
        unknown = set(item.requirement_keys) - requirement_keys
        if unknown:
            problems.append(f"{item.key} refers to unknown requirements: {', '.join(sorted(unknown))}")
    for diagram in output.diagrams:
        problems += diagram_problems(diagram.name, diagram.mermaid)
    if isinstance(output, IAMModernizationPlan):
        problems += wave_problems(output)
    return problems


def wave_problems(plan: IAMModernizationPlan) -> list[str]:
    position = {name: wave.number for wave in plan.waves for name in wave.applications}
    problems = [f"{a.name} is not in any wave" for a in plan.applications if a.name not in position]
    for app in plan.applications:
        for needed in app.depends_on:
            if position.get(needed, 0) >= position.get(app.name, 0):
                problems.append(f"{app.name} moves before {needed}, which it depends on")
    try:
        order_waves([a.model_dump() for a in plan.applications])
    except ValueError as exc:
        problems.append(str(exc))
    return problems


def find_conflicts(decisions: dict[str, dict[str, Any]], resolved: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`decisions` maps agent -> setting -> {value, reason}."""
    done = {r["key"] for r in resolved}
    options: dict[str, list[dict[str, Any]]] = {}
    for agent, settings in sorted(decisions.items()):
        for key, choice in settings.items():
            options.setdefault(key, []).append({"agent": agent, **choice})
    return [
        {"key": key, "options": choices}
        for key, choices in sorted(options.items())
        if key not in done and len({c["value"] for c in choices}) > 1
    ]


def uncovered_requirements(requirements: list[dict[str, Any]], outputs: list[dict[str, Any]]) -> list[str]:
    linked = {key for o in outputs for r in o["recommendations"] for key in r["requirement_keys"]}
    return [r["key"] for r in requirements if r["key"] not in linked]
