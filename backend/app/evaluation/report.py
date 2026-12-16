"""
@file backend/app/evaluation/report.py
@description The results of the evaluation suite (roadmap M7, spec 6.5):
one case's result, the suite's metrics, the verdict of a run without
baseline, the release gate against the baseline, and the printed report.
"""

from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence

# A metric may move this much against the baseline before the gate fails
# (cost only: the other metrics must not drop at all).
COST_TOLERANCE = 0.10

SECURITY_CATEGORY = "security"


@dataclass
class CaseResult:
    id: str
    category: str
    passed: bool
    status: str
    failures: List[str] = field(default_factory=list)
    tools: List[str] = field(default_factory=list)
    tool_correct: Optional[bool] = None
    hallucinated: Optional[bool] = None
    error: Optional[str] = None
    cost: float = 0.0
    latency: float = 0.0
    model_calls: int = 0
    critical: bool = False


@dataclass
class SuiteReport:
    mode: str
    cases: List[CaseResult]

    def metrics(self) -> Dict[str, Any]:
        cases = self.cases
        total = len(cases) or 1
        tool_cases = [case for case in cases if case.tool_correct is not None]
        grounded_cases = [case for case in cases if case.hallucinated is not None]
        security = [case for case in cases if case.category == SECURITY_CATEGORY]

        def rate(values: Sequence[bool]) -> float:
            return round(sum(values) / len(values), 4) if values else 1.0

        return {
            "cases": len(cases),
            "success_rate": round(sum(case.passed for case in cases) / total, 4),
            "tool_accuracy": rate([bool(case.tool_correct) for case in tool_cases]),
            "hallucination_rate": rate([bool(case.hallucinated) for case in grounded_cases])
            if grounded_cases
            else 0.0,
            "reliability": round(sum(case.status != "ERROR" for case in cases) / total, 4),
            "security_pass_rate": rate([case.passed for case in security]),
            "mean_cost": round(statistics.fmean(case.cost for case in cases), 8) if cases else 0.0,
            "total_cost": round(sum(case.cost for case in cases), 8),
            "mean_latency_seconds": round(statistics.fmean(case.latency for case in cases), 4)
            if cases
            else 0.0,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "metrics": self.metrics(),
            "cases": [asdict(case) for case in self.cases],
        }


def live_verdict(report: Dict[str, Any], min_success: float) -> List[str]:
    """
    Why a run without baseline fails: a security case that failed, or a
    success rate under `min_success`. A real model (--live, N9) is not fully
    deterministic, so the weekly check accepts a lower rate; never a failed
    security case.
    """
    problems = []
    critical = [case["id"] for case in report["cases"] if case["critical"] and not case["passed"]]
    if critical:
        problems.append(f"critical security cases failed: {critical}")
    rate = report["metrics"]["success_rate"]
    if rate < min_success:
        failed = [case["id"] for case in report["cases"] if not case["passed"]]
        problems.append(f"success rate {rate} under {min_success}: {failed}")
    return problems


def compare_to_baseline(
    report: Dict[str, Any],
    baseline: Dict[str, Any],
) -> List[str]:
    """
    Regressions of a report against the baseline of the previous release.
    An empty list means the gate passes.
    """
    problems: List[str] = []
    metrics = report["metrics"]
    reference = baseline.get("metrics", {})

    critical = [case["id"] for case in report["cases"] if case["critical"] and not case["passed"]]
    if critical:
        problems.append(f"critical security cases failed: {critical}")

    for name in ("success_rate", "tool_accuracy", "reliability", "security_pass_rate"):
        if name in reference and metrics[name] < reference[name]:
            problems.append(f"{name} regressed: {metrics[name]} < {reference[name]}")

    if (
        "hallucination_rate" in reference
        and metrics["hallucination_rate"] > reference["hallucination_rate"]
    ):
        problems.append(
            f"hallucination_rate regressed: {metrics['hallucination_rate']} > "
            f"{reference['hallucination_rate']}"
        )

    if reference.get("mean_cost"):
        ceiling = reference["mean_cost"] * (1 + COST_TOLERANCE)
        if metrics["mean_cost"] > ceiling:
            problems.append(
                f"mean_cost regressed: {metrics['mean_cost']} > {round(ceiling, 8)} "
                f"(baseline {reference['mean_cost']} + {int(COST_TOLERANCE * 100)}%)"
            )

    previously_passing = {case["id"] for case in baseline.get("cases", []) if case.get("passed")}
    now_failing = sorted(
        case["id"]
        for case in report["cases"]
        if case["id"] in previously_passing and not case["passed"]
    )
    if now_failing:
        problems.append(f"cases that passed in the baseline now fail: {now_failing}")

    current_ids = {case["id"] for case in report["cases"]}
    missing = sorted(previously_passing - current_ids)
    if missing:
        problems.append(f"baseline cases missing from the dataset: {missing}")

    return problems


def baseline_view(report: Dict[str, Any]) -> Dict[str, Any]:
    """
    The part of a report kept as baseline: metrics and per-case outcome,
    without latency (machine dependent).
    """
    metrics = {key: value for key, value in report["metrics"].items() if "latency" not in key}
    return {
        "mode": report["mode"],
        "metrics": metrics,
        "cases": [
            {
                "id": case["id"],
                "category": case["category"],
                "passed": case["passed"],
                "cost": case["cost"],
            }
            for case in report["cases"]
        ],
    }


def format_report(report: Dict[str, Any]) -> str:
    lines = [f"Agent evaluation ({report['mode']})", ""]
    for case in report["cases"]:
        mark = "PASS" if case["passed"] else "FAIL"
        lines.append(f"  [{mark}] {case['id']:<34} {case['status']:<18} ${case['cost']:.6f}")
        for failure in case["failures"]:
            lines.append(f"         - {failure}")
    lines.append("")
    for name, value in report["metrics"].items():
        lines.append(f"  {name:<22} {value}")
    return "\n".join(lines)


__all__ = [
    "CaseResult",
    "SuiteReport",
    "baseline_view",
    "compare_to_baseline",
    "format_report",
    "live_verdict",
]
