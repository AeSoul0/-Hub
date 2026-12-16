"""
@file tests/support/desktop_browser.py
@description Start the same Chromium for desktop tests with or without a running engine.
"""

import os
from typing import Any


def launch_chromium(playwright: Any) -> Any:
    try:
        return playwright.chromium.launch()
    except Exception:
        fixed = "/opt/pw-browsers/chromium"
        if os.path.exists(fixed):
            return playwright.chromium.launch(executable_path=fixed)
        raise
