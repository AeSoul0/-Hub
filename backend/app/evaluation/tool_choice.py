"""
@file backend/app/evaluation/tool_choice.py
@description Tool choice benchmark (Z8, ADR-073): for every tool of ÆHub,
requests in Italian and English that need it, and whether the skill index
(ADR-021) shows it to the run.

The registry is the product's own (every native skill, as at start), the
selection is the product's (select_tools with the default k). A request
passes when its tool is among the tools picked. When nothing in a request
matches any tool, every tool is shown: the model can still choose, but the
index did not pick it, so it counts as a miss and is reported as such.

Every tool must have requests (evals/tool_selection/requests.json), except
the plan tools, which every run sees: a new tool without them fails the
benchmark. The release gate fails when the share of requests whose tool is
picked drops below the committed baseline or the floor.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
REQUESTS_PATH = ROOT / "evals" / "tool_selection" / "requests.json"
FLOOR = 0.95


# Tools that exist only once something is set up: two apps, two devices.
SETUP_APPS = json.dumps({"spotify": "spotify", "calcolatrice": "gnome-calculator"})
SETUP_DEVICES = {
    "devices": [
        {
            "id": "living_light",
            "name": "Living room light",
            "type": "light",
            "topic": "bench/living_light/set",
        },
        {"id": "front_door", "name": "Front door", "type": "lock", "topic": "bench/front_door/set"},
    ]
}


def product_registry() -> Any:
    """
    Every native skill as at start, with the tools that depend on the setup
    or the machine present: the apps and the home devices configured, the
    browser installed, not in a container. The benchmark is the same on
    every machine.
    """
    import tempfile

    from app.skills.registry import SkillRegistry

    with tempfile.TemporaryDirectory() as folder:
        devices = Path(folder) / "home.json"
        devices.write_text(json.dumps(SETUP_DEVICES), encoding="utf-8")
        with (
            patch.dict(os.environ, {"AEHUB_APPS": SETUP_APPS, "AEHUB_HOME_DEVICES": str(devices)}),
            patch("app.home.store.stored_devices", return_value={}),
            patch("app.skills.apps_skill.in_container", return_value=False),
            patch("app.skills.browser_skill.browser_available", return_value=True),
        ):
            registry = SkillRegistry()
            registry.load_from_package()
            # The tools are listed from the metadata, read now, while set up.
            return _Frozen(registry)


class _Frozen:
    """A registry's tool names and metadata, read once."""

    def __init__(self, registry: Any) -> None:
        self._names = list(registry.get_registered_tool_names())
        self._metadata = {name: registry.get_tool_metadata(name) for name in self._names}

    def get_registered_tool_names(self) -> List[str]:
        return list(self._names)

    def get_tool_metadata(self, name: str) -> Any:
        return self._metadata.get(name)


def run_bench(
    requests: Optional[Dict[str, List[str]]] = None, registry: Any = None
) -> Dict[str, Any]:
    from app.agent_engine import tool_selection

    requests = (
        requests if requests is not None else json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))
    )
    environment = {
        "AEHUB_TOOL_SELECTION": "on",
        "AEHUB_SKILL_INDEX_PATH": ":memory:",
        "AEHUB_DISABLED_TOOLS": "",
    }

    with (
        patch.dict(os.environ, environment),
        patch.object(tool_selection, "top_k", lambda: tool_selection.DEFAULT_TOP_K),
    ):
        registry = registry if registry is not None else product_registry()
        tools = [
            name
            for name in registry.get_registered_tool_names()
            if name not in tool_selection.ALWAYS_TOOLS
        ]
        results: List[Dict[str, Any]] = []
        for tool, phrases in sorted(requests.items()):
            for phrase in phrases:
                picked = tool_selection.select_tools(registry, phrase)
                results.append(
                    {
                        "tool": tool,
                        "request": phrase,
                        "picked": picked is not None and tool in picked,
                        "fallback": picked is None,
                        "shown": picked,
                    }
                )

    total = len(results) or 1
    return {
        "missing_tools": sorted(set(tools) - set(requests)),
        "unknown_tools": sorted(set(requests) - set(tools)),
        "metrics": {
            "requests": len(results),
            "tools": len(requests),
            "accuracy": round(sum(r["picked"] for r in results) / total, 4),
            "fallback_rate": round(sum(r["fallback"] for r in results) / total, 4),
        },
        "results": results,
    }


def compare(report: Dict[str, Any], baseline: Dict[str, Any]) -> List[str]:
    problems: List[str] = []
    if report["missing_tools"]:
        problems.append(
            f"tools without requests in {REQUESTS_PATH.name}: {report['missing_tools']}"
        )
    if report["unknown_tools"]:
        problems.append(f"requests for tools that do not exist: {report['unknown_tools']}")
    accuracy = report["metrics"]["accuracy"]
    reference = baseline.get("metrics", {}).get("accuracy")
    if reference is not None and accuracy < reference:
        problems.append(f"accuracy regressed: {accuracy} < {reference}")
    if accuracy < FLOOR:
        problems.append(f"accuracy below the floor: {accuracy} < {FLOOR}")
    passing = {item["request"] for item in baseline.get("picked", [])}
    lost = sorted(
        r["request"] for r in report["results"] if r["request"] in passing and not r["picked"]
    )
    if lost:
        problems.append(f"requests whose tool was picked in the baseline are not now: {lost}")
    return problems


def baseline_view(report: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "metrics": report["metrics"],
        "picked": [
            {"tool": r["tool"], "request": r["request"]} for r in report["results"] if r["picked"]
        ],
    }


def format_report(report: Dict[str, Any]) -> str:
    lines = ["Tool choice benchmark", ""]
    for result in report["results"]:
        if not result["picked"]:
            why = (
                "nothing matched, all tools shown"
                if result["fallback"]
                else f"shown {result['shown']}"
            )
            lines.append(f"  [MISS] {result['tool']:<28} {result['request']!r}: {why}")
    lines.append("")
    for name, value in report["metrics"].items():
        lines.append(f"  {name:<14} {value}")
    return "\n".join(lines)


def run(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="ÆHub tool choice benchmark.")
    parser.add_argument("--baseline", type=Path, help="fail on regressions against this baseline")
    parser.add_argument(
        "--update-baseline", action="store_true", help="write the baseline instead of checking it"
    )
    parser.add_argument("--report", type=Path, help="write the full JSON report here")
    args = parser.parse_args(argv)

    report = run_bench()
    print(format_report(report))
    if args.report:
        args.report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if args.baseline is not None and args.update_baseline:
        args.baseline.write_text(
            json.dumps(baseline_view(report), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"\nBaseline written to {args.baseline}")
        return 0
    baseline = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else {}
    problems = compare(report, baseline)
    for problem in problems:
        print(f"\nFAILED: {problem}")
    return 1 if problems else 0
