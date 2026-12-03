"""
@file scripts/check_frontend_perf.py
@description Z9 (ADR-077): the frontend's weight and speed, after `npm run
build`.

    python scripts/check_frontend_perf.py                 the bundle ceilings
    python scripts/check_frontend_perf.py --lighthouse URL also Lighthouse on
                                                          the main pages of the
                                                          running build

Bundle: for every page Next.js prerendered, the JavaScript and CSS the page
loads at once (its <script> and stylesheet tags), gzip-compressed as the
browser receives them, against a ceiling. The wake word's ONNX runtime
(about 15 MB) must never be among them: it loads only when the wake word is
on.

Lighthouse: the Performance score of the main pages, on the phone profile
(a slow CPU and network, Lighthouse's default and its strictest), at least
LIGHTHOUSE_FLOOR. Lighthouse is fetched by npx at a fixed version.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
NEXT = ROOT / "frontend" / ".next"

# Gzip KB a page loads at once. Today the heaviest is the Nucleo, about 211.
JS_CEILING_KB = 240.0
CSS_CEILING_KB = 20.0
LIGHTHOUSE = "lighthouse@13.6.0"
LIGHTHOUSE_FLOOR = 90
LIGHTHOUSE_PAGES = ("/", "/control-plane", "/control-plane/runs", "/control-plane/settings", "/control-plane/documents")

_SCRIPT = re.compile(r'src="/_next/(static/[^"]+\.js)"')
_STYLE = re.compile(r'href="/_next/(static/[^"]+\.css)"')




def bundle_report(next_dir: Path = NEXT) -> Dict[str, Dict[str, float]]:
    """Page -> gzip KB of the JavaScript and CSS it loads at once."""
    pages: Dict[str, Dict[str, float]] = {}
    root = next_dir / "server" / "app"
    for html in sorted(root.rglob("*.html")):
        name = html.relative_to(root).with_suffix("").as_posix()
        if name.startswith("_global-error"):
            continue
        text = html.read_text(encoding="utf-8")
        scripts = sorted(set(_SCRIPT.findall(text)))
        styles = sorted(set(_STYLE.findall(text)))
        pages[name] = {
            "js_kb": round(sum(len(gzip.compress((next_dir / s).read_bytes(), 9)) for s in scripts) / 1024, 1),
            "css_kb": round(sum(len(gzip.compress((next_dir / s).read_bytes(), 9)) for s in styles) / 1024, 1),
            "wasm": 1.0 if ".wasm" in text else 0.0,
        }
    return pages


def bundle_problems(pages: Dict[str, Dict[str, float]]) -> List[str]:
    problems: List[str] = []
    if not pages:
        problems.append("no prerendered page found: run npm run build first")
    for name, page in pages.items():
        if page["js_kb"] > JS_CEILING_KB:
            problems.append(f"{name}: {page['js_kb']} KB of JavaScript at load, over {JS_CEILING_KB} KB")
        if page["css_kb"] > CSS_CEILING_KB:
            problems.append(f"{name}: {page['css_kb']} KB of CSS at load, over {CSS_CEILING_KB} KB")
        if page["wasm"]:
            problems.append(f"{name}: the page names a .wasm file at load (the ONNX runtime must load on demand)")
    return problems


def lighthouse(url: str, page: str) -> Tuple[int, Dict[str, str]]:
    """Performance score and the main measures of one page, phone profile."""
    npx = shutil.which("npx")
    if npx is None:
        raise RuntimeError("npx is required for Lighthouse")
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "report.json"
        subprocess.run(
            [
                npx, "--yes", LIGHTHOUSE, url.rstrip("/") + page,
                "--only-categories=performance",
                "--chrome-flags=--headless=new --no-sandbox",
                "--output=json", f"--output-path={output}", "--quiet",
            ],
            check=True,
            timeout=300,
            env=dict(os.environ),
        )
        report = json.loads(output.read_text(encoding="utf-8"))
    audits = report["audits"]
    measures = {
        label: audits[key]["displayValue"]
        for label, key in (
            ("FCP", "first-contentful-paint"),
            ("LCP", "largest-contentful-paint"),
            ("TBT", "total-blocking-time"),
            ("CLS", "cumulative-layout-shift"),
        )
    }
    return round(report["categories"]["performance"]["score"] * 100), measures


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="The frontend's weight and speed (Z9).")
    parser.add_argument("--lighthouse", metavar="URL", help="also run Lighthouse on the build served at URL")
    args = parser.parse_args(argv)

    pages = bundle_report()
    print(f"JavaScript and CSS each page loads at once (gzip; ceilings {JS_CEILING_KB} and {CSS_CEILING_KB} KB):")
    for name, page in pages.items():
        print(f"  {name:<32} JS {page['js_kb']:>6.1f} KB   CSS {page['css_kb']:>5.1f} KB")
    problems = bundle_problems(pages)

    if args.lighthouse:
        print(f"\nLighthouse Performance, phone profile (at least {LIGHTHOUSE_FLOOR}):")
        for page in LIGHTHOUSE_PAGES:
            score, measures = lighthouse(args.lighthouse, page)
            print(f"  {page:<28} {score:>3}   " + "  ".join(f"{k} {v}" for k, v in measures.items()))
            if score < LIGHTHOUSE_FLOOR:
                problems.append(f"Lighthouse Performance of {page}: {score}, under {LIGHTHOUSE_FLOOR}")

    for problem in problems:
        print(f"\nFAILED: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
