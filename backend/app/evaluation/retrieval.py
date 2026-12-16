"""
@file backend/app/evaluation/retrieval.py
@description Retrieval benchmark of the document search (Z7, ADR-068).

A fixed corpus (evals/retrieval/corpus) and questions with a known answer
(evals/retrieval/questions.json): each names the file that holds the answer
and a phrase of it. The corpus is indexed with the product's DocumentIndex
(same chunking, same hybrid search) on an in-memory database, then every
question is searched.

Measures:
- recall_at_5: the answer's file is among the first 5 hits;
- recall_at_1 and mrr: how high it comes;
- citation_accuracy: the citation of the first hit from that file resolves
  to an indexed passage (missing_citations finds nothing) and that passage
  holds the answer phrase (or one of them, when the file says it twice). A citation that points to the right file but the
  wrong place counts as wrong.

The release gate fails when a measure drops below the committed baseline
(evals/retrieval_baseline.json) or below the floors here. The offline run
uses the "hash" embedder, as the agent suite; `--embedder st` measures the
real model on a PC that has it.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[3]
BENCH_DIR = ROOT / "evals" / "retrieval"
CORPUS_DIR = BENCH_DIR / "corpus"
QUESTIONS_PATH = BENCH_DIR / "questions.json"

WORKSPACE = "retrieval-bench"
TOP_K = 5

# Below these the gate fails whatever the baseline says.
FLOORS = {"recall_at_5": 0.9, "citation_accuracy": 0.9}
GATED = ("recall_at_5", "recall_at_1", "mrr", "citation_accuracy")

EMBEDDERS = {"hash": "hash", "st": "sentence-transformers"}


@dataclass
class QuestionResult:
    id: str
    rank: Optional[int]
    citation: Optional[str] = None
    citation_correct: bool = False
    hits: List[str] = field(default_factory=list)


def load_questions(path: Path = QUESTIONS_PATH) -> List[Dict[str, Any]]:
    questions: List[Dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    ids = [question["id"] for question in questions]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate question id in the retrieval benchmark.")
    for question in questions:
        if not (CORPUS_DIR / question["path"]).is_file():
            raise ValueError(f"{question['id']}: no file {question['path']} in the corpus.")
    return questions


def _session_factory() -> Any:
    from app.domain.models.documents import DocumentFile
    from app.domain.models.identity import Base
    from app.domain.models.memory import MemoryChunk

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    tables = Base.metadata.tables
    Base.metadata.create_all(
        engine, tables=[tables[MemoryChunk.__tablename__], tables[DocumentFile.__tablename__]]
    )
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _answers(question: Dict[str, Any]) -> List[str]:
    """The phrases that make a passage an answer: one, or a list when it is said in more places."""
    answer = question["answer"]
    return [answer] if isinstance(answer, str) else list(answer)


def _normalize(text: str) -> str:
    return " ".join(text.split()).lower()


def run_bench(
    questions: Optional[List[Dict[str, Any]]] = None,
    embedder: str = "hash",
    corpus: Path = CORPUS_DIR,
) -> Dict[str, Any]:
    from app.documents.index import DocumentIndex, missing_citations
    from app.memory.embeddings import get_embedder

    questions = questions if questions is not None else load_questions()
    results: List[QuestionResult] = []

    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.dict(
            os.environ, {"AEHUB_EMBEDDER": EMBEDDERS[embedder], "AEHUB_MEMORY_ENABLED": "1"}
        ),
    ):
        # A copy: the index records mtimes, the corpus stays untouched.
        workspace = Path(tmp) / "workspace"
        for source in corpus.rglob("*"):
            if source.is_file():
                target = workspace / source.relative_to(corpus)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source.read_bytes())

        factory = _session_factory()
        index = DocumentIndex(
            WORKSPACE, root=workspace, embedder=get_embedder(), session_factory=factory
        )
        index.sync()

        for question in questions:
            hits = index.search(question["question"], limit=TOP_K)
            paths = [hit.path for hit in hits]
            rank = paths.index(question["path"]) + 1 if question["path"] in paths else None
            result = QuestionResult(
                id=question["id"], rank=rank, hits=[hit.citation for hit in hits]
            )
            if rank is not None:
                hit = hits[rank - 1]
                passage = index.passage(hit.path, hit.locator) or ""
                result.citation = hit.citation
                result.citation_correct = not missing_citations(
                    hit.citation, WORKSPACE, session_factory=factory
                ) and any(
                    _normalize(answer) in _normalize(passage) for answer in _answers(question)
                )
            results.append(result)

    return {
        "embedder": embedder,
        "metrics": metrics(results),
        "questions": [asdict(r) for r in results],
    }


def metrics(results: Sequence[QuestionResult]) -> Dict[str, Any]:
    total = len(results) or 1
    return {
        "questions": len(results),
        "recall_at_5": round(sum(r.rank is not None for r in results) / total, 4),
        "recall_at_1": round(sum(r.rank == 1 for r in results) / total, 4),
        "mrr": round(sum(1 / r.rank for r in results if r.rank) / total, 4),
        "citation_accuracy": round(sum(r.citation_correct for r in results) / total, 4),
    }


def compare(report: Dict[str, Any], baseline: Dict[str, Any]) -> List[str]:
    """Regressions against the baseline and the floors; empty means the gate passes."""
    problems: List[str] = []
    current = report["metrics"]
    reference = baseline.get("metrics", {})
    for name in GATED:
        if name in reference and current[name] < reference[name]:
            problems.append(f"{name} regressed: {current[name]} < {reference[name]}")
    for name, floor in FLOORS.items():
        if current[name] < floor:
            problems.append(f"{name} below the floor: {current[name]} < {floor}")
    passing = {q["id"] for q in baseline.get("questions", []) if q.get("found")}
    lost = sorted(q["id"] for q in report["questions"] if q["id"] in passing and q["rank"] is None)
    if lost:
        problems.append(f"questions found in the baseline are not found now: {lost}")
    return problems


def baseline_view(report: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "embedder": report["embedder"],
        "metrics": report["metrics"],
        "questions": [{"id": q["id"], "found": q["rank"] is not None} for q in report["questions"]],
    }


def format_report(report: Dict[str, Any]) -> str:
    lines = [f"Retrieval benchmark ({report['embedder']})", ""]
    for question in report["questions"]:
        rank = question["rank"] or "-"
        mark = "OK " if question["citation_correct"] else "MISS"
        lines.append(f"  [{mark}] {question['id']:<24} rank {rank}")
        if not question["citation_correct"]:
            lines.append(f"         hits: {question['hits']}")
    lines.append("")
    for name, value in report["metrics"].items():
        lines.append(f"  {name:<18} {value}")
    return "\n".join(lines)


def run(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="ÆHub retrieval benchmark of the document search.")
    parser.add_argument("--embedder", choices=sorted(EMBEDDERS), default="hash")
    parser.add_argument("--baseline", type=Path, help="fail on regressions against this baseline")
    parser.add_argument(
        "--update-baseline", action="store_true", help="write the baseline instead of checking it"
    )
    parser.add_argument("--report", type=Path, help="write the full JSON report here")
    args = parser.parse_args(argv)

    report = run_bench(embedder=args.embedder)
    print(format_report(report))
    if args.report:
        args.report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    if args.baseline is None:
        problems = compare(report, {})
    elif args.update_baseline:
        args.baseline.write_text(
            json.dumps(baseline_view(report), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"\nBaseline written to {args.baseline}")
        return 0
    else:
        problems = compare(report, json.loads(args.baseline.read_text(encoding="utf-8")))

    for problem in problems:
        print(f"\nFAILED: {problem}")
    return 1 if problems else 0
