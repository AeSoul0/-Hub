"""
@file scripts/mcp_client_metadata.py
@description ÆHub's OAuth Client ID Metadata Document for MCP servers
(ADR-097): the registration the MCP specification of July 2026 prefers.

Publish the JSON this prints at the https address given (a static page is
enough), then set AEHUB_MCP_CLIENT_METADATA_URL to that address. The
authorization servers that support such documents read it instead of
registering ÆHub again; the others keep dynamic registration.

    python scripts/mcp_client_metadata.py https://example.github.io/aehub/client.json
    python scripts/mcp_client_metadata.py URL --redirect https://aehub.example.com/api/tools/mcp/oauth/callback

Without --redirect the document names the desktop app's return addresses on
this computer: a loopback address matches whatever port the app has
(RFC 8252, section 7.3).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.skills.mcp_oauth import CALLBACK_PATH, client_metadata_document  # noqa: E402

LOOPBACK = [f"http://127.0.0.1{CALLBACK_PATH}", f"http://localhost{CALLBACK_PATH}"]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("url", help="where the document will be published (https, with a path)")
    parser.add_argument(
        "--redirect", action="append", default=[], help="a return address (repeatable)"
    )
    args = parser.parse_args(argv)

    parts = urlsplit(args.url)
    if parts.scheme != "https" or parts.path in ("", "/"):
        print(
            "The address must be https and have a path, like https://example.org/aehub/client.json.",
            file=sys.stderr,
        )
        return 2
    print(
        json.dumps(
            client_metadata_document(args.url, args.redirect or LOOPBACK),
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
