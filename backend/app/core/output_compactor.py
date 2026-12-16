"""
@file backend/app/core/output_compactor.py
@description Tool and terminal output, without its noise, before the model reads it (ADR-087).

The principles of RTK (rtk-ai/rtk, Apache-2.0 CLI), in Python and for every
tool: the model reads what a person would look at, not what a terminal
printed for a screen.

- Noise goes: colour codes, progress bars redrawn with a carriage return,
  trailing spaces, runs of blank lines.
- A line repeated three or more times in a row is written once, with how
  many more times it came.
- An output longer than its share of the context keeps its start, its end
  and, from the middle, every line that reports a problem (error, failure,
  exception, warning, denied...) with the line before and after it; a marker
  says how many lines were left out and that the whole output stays in the
  run's record.
- Never worse: when the result is not shorter, the output goes as it was.

Deterministic, no model call. Used twice: by the Tool Gateway, on an output
longer than the tool's `max_output`, before it is cut (so the cut never
drops a failure in the middle); and by the Context Manager on every result
it puts in a request. The durable run state keeps every observation as the
gateway returned it; the Context Manager compacts only the model's input.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

# CSI and OSC escape sequences (colours, cursor moves, hyperlinks, titles).
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
# A line that reports a problem, in English or Italian.
_PROBLEM = re.compile(
    r"error|errore|fail|fallit|exception|eccezione|traceback|warn|avviso|denied|negat|"
    r"not found|non trovat|panic|fatal|critical|refused|rifiutat|timed? ?out|abort|"
    r"\bexit code [1-9]|\bE\d{3,4}\b|^\s*E\s",
    re.IGNORECASE,
)
# Lines of the start and the end kept whole in a long output.
HEAD_LINES = 40
TAIL_LINES = 40
# Lines around a problem line in the middle.
PROBLEM_CONTEXT = 1
# A line repeated at least this many times in a row is written once.
REPEAT_MIN = 3

OMITTED = "[... {count} lines omitted; the whole output stays in the run's record ...]"
REPEATED = "[... the line above {count} more times]"


def _clean_lines(text: str) -> List[str]:
    """The text as a person would read it on screen."""
    text = _ANSI.sub("", text.replace("\r\n", "\n"))
    lines: List[str] = []
    blank = False
    for raw in text.split("\n"):
        # A progress bar redrawn with \r: only its last state is on screen.
        line = raw.rsplit("\r", 1)[-1].rstrip()
        if not line:
            if blank:
                continue
            blank = True
        else:
            blank = False
        lines.append(line)
    return lines


def _fold_repeats(lines: List[str]) -> List[str]:
    folded: List[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        end = index + 1
        while end < len(lines) and lines[end] == line:
            end += 1
        count = end - index
        if count >= REPEAT_MIN and line.strip():
            folded.extend([line, REPEATED.format(count=count - 1)])
        else:
            folded.extend(lines[index:end])
        index = end
    return folded


def _keep_ranges(lines: List[str]) -> List[Tuple[int, int]]:
    """The ranges of a long output that stay: the start, the problems in the middle, the end."""
    total = len(lines)
    keep = [False] * total
    for index in range(min(HEAD_LINES, total)):
        keep[index] = True
    for index in range(max(0, total - TAIL_LINES), total):
        keep[index] = True
    for index in range(HEAD_LINES, max(HEAD_LINES, total - TAIL_LINES)):
        if _PROBLEM.search(lines[index]):
            for near in range(
                max(0, index - PROBLEM_CONTEXT), min(total, index + PROBLEM_CONTEXT + 1)
            ):
                keep[near] = True
    ranges: List[Tuple[int, int]] = []
    start: Optional[int] = None
    for index, kept in enumerate(keep + [False]):
        if kept and start is None:
            start = index
        elif not kept and start is not None:
            ranges.append((start, index))
            start = None
    return ranges


def _shorten(lines: List[str]) -> List[str]:
    ranges = _keep_ranges(lines)
    out: List[str] = []
    previous = 0
    for start, end in ranges:
        if start > previous:
            out.append(OMITTED.format(count=start - previous))
        out.extend(lines[start:end])
        previous = end
    if previous < len(lines):
        out.append(OMITTED.format(count=len(lines) - previous))
    return out


def compact_output(text: str, max_chars: Optional[int] = None) -> str:
    """
    The output without its noise; when it is still longer than max_chars,
    its start, its problems and its end. Never longer than the original.
    """
    if not text:
        return text
    lines = _fold_repeats(_clean_lines(text))
    if (
        max_chars is not None
        and sum(len(line) + 1 for line in lines) > max_chars
        and len(lines) > HEAD_LINES + TAIL_LINES
    ):
        lines = _shorten(lines)
    compacted = "\n".join(lines)
    return compacted if len(compacted) < len(text) else text


__all__ = ["HEAD_LINES", "OMITTED", "REPEATED", "TAIL_LINES", "compact_output"]
