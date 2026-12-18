"""
@file tests/support/voice_test_data.py
@description Recording voice synthesizer and HTTP response doubles for provider tests.
"""

from __future__ import annotations

from typing import Any, List, Tuple


class FakeTTS:
    def __init__(self) -> None:
        self.spoken: List[str] = []

    def synthesize(self, text: str) -> Tuple[bytes, str]:
        self.spoken.append(text)
        return b"RIFF-local", "audio/wav"


class FakeResponse:
    def __init__(self, status_code: int, content: bytes = b"", body: Any = None) -> None:
        self.status_code = status_code
        self.content = content
        self.reason_phrase = "Unauthorized" if status_code == 401 else "OK"
        self._body = body

    def json(self) -> Any:
        if self._body is None:
            raise ValueError("no json")
        return self._body
