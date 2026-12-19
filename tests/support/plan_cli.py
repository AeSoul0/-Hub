"""
@file tests/support/plan_cli.py
@description Cross-platform CLI doubles and messages shared by subscription adapter tests.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

from pydantic_ai.messages import ModelRequest, UserPromptPart

WINDOWS = os.name == "nt"


def fake_program(folder: Path, name: str, source: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / f"fake_{name}.py"
    if WINDOWS:
        script.write_text(source, encoding="utf-8")
        program = folder / f"{name}.cmd"
        program.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        program = folder / name
        program.write_text(f"#!{sys.executable}\n{source}", encoding="utf-8")
        program.chmod(0o755)
    return program


def seen(folder: Path) -> Dict[str, Any]:
    return json.loads((folder / "seen.json").read_text(encoding="utf-8"))


def ask(text: str, instructions: str = "Be brief.") -> List[Any]:
    return [ModelRequest(parts=[UserPromptPart(content=text)], instructions=instructions)]
