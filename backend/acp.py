"""
@file backend/acp.py
@description Aurora for editors: the Agent Client Protocol agent (ADR-098).

An ACP editor (Zed, JetBrains, Neovim, …) starts this script and speaks
JSON-RPC to it on stdin and stdout. It is a bridge to the ÆHub that is
already running (the desktop app or Docker), not a second engine:

    python acp.py            the agent, for the editor
    python acp.py --login    connects this computer's editors to ÆHub, once,
                             in a terminal (ACP terminal authentication)
    python acp.py --logout   forgets the saved device key

Only the standard library and httpx are needed to start: the backend's
application is not imported, so the editor gets its `initialize` answer at
once even on a slow disk.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import io
import json
import logging
import os
import sys
from pathlib import Path
from typing import BinaryIO, List, Optional, Protocol

BACKEND_DIR = Path(__file__).resolve().parent
DEVICE_NAME = "Editor (ACP)"


class KeyStore(Protocol):
    """The launcher's system keyring (scripts/aehub.py)."""

    def get(self, key: str) -> Optional[str]: ...

    def set(self, key: str, value: str) -> None: ...

    def delete(self, key: str) -> None: ...


def version() -> str:
    """The app's version where the repository or the installed app has it."""
    if os.getenv("AEHUB_APP_VERSION"):
        return os.environ["AEHUB_APP_VERSION"]
    for candidate in (
        BACKEND_DIR.parent / "desktop" / "src-tauri" / "tauri.conf.json",
        BACKEND_DIR / "version.json",
    ):
        try:
            found = json.loads(candidate.read_text(encoding="utf-8")).get("version")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(found, str) and found:
            return found
    return "dev"


def data_dir(argument: Optional[str]) -> Path:
    if argument:
        return Path(argument)
    from desktop import default_data_dir

    return default_data_dir()


def open_store() -> Optional[KeyStore]:
    """The system keyring through the launcher's code, or None when there is none."""
    from desktop import load_launcher

    try:
        store: KeyStore = load_launcher().open_store()
        return store
    except Exception as error:  # noqa: BLE001 - without a keyring the key comes from AEHUB_ACP_KEY
        print(f"No system keyring: {error}", file=sys.stderr)
        return None


def load_key(store: Optional[KeyStore]) -> Optional[str]:
    from app.acp.credentials import ACP_KEY_NAME

    configured = os.getenv("AEHUB_ACP_KEY", "").strip()
    if configured:
        return configured
    if store is None:
        return None
    return store.get(ACP_KEY_NAME)


# ------------------------------------------------------------------ login


def login(url: str, store: Optional[KeyStore]) -> int:
    """Enroll this computer's editors as a device (with the owner's yes) and keep its key."""
    import httpx

    from app.acp.credentials import ACP_KEY_NAME, is_device_key

    if store is None:
        print("Without a system keyring, set AEHUB_ACP_KEY in the editor's settings instead.")
        return 1

    owner = store.get("AEHUB_SECRET_KEY")
    with httpx.Client(base_url=url, timeout=20, trust_env=False) as http:
        try:
            if owner:
                print(f"ÆHub: {url}")
                print("Gli editor di questo computer potranno usare Aurora a tuo nome.")
                print("Le azioni rischiose chiederanno sempre la tua approvazione.")
                if input("Collegare gli editor? [s/N] ").strip().lower() not in (
                    "s",
                    "si",
                    "sì",
                    "y",
                    "yes",
                ):
                    print("Nessun collegamento.")
                    return 1
                signed = http.post("/api/auth/login", json={"key": owner})
                cookie = signed.cookies.get("aehub_session_token")
                if signed.status_code != 200 or not cookie:
                    print(f"ÆHub ha rifiutato l'accesso ({signed.status_code}).")
                    return 1
                enrolled = http.post(
                    "/api/system/access-devices",
                    json={"name": DEVICE_NAME, "confirm": True},
                    headers={"Cookie": f"aehub_session_token={cookie}"},
                )
                key = enrolled.json().get("key") if enrolled.status_code == 201 else None
            else:
                print("Crea una chiave in ÆHub: SISTEMA → Aggiungi dispositivo.")
                key = getpass.getpass("Chiave del dispositivo: ").strip()
                checked = (
                    http.post("/api/v1/session", json={"key": key}) if is_device_key(key) else None
                )
                if checked is None or checked.status_code != 200:
                    key = None
        except httpx.HTTPError:
            print(f"ÆHub non risponde su {url}: avvialo e riprova.")
            return 1

    if not isinstance(key, str) or not is_device_key(key):
        print("La chiave non è stata accettata.")
        return 1
    store.set(ACP_KEY_NAME, key)
    print(
        f"Fatto: gli editor sono collegati come «{DEVICE_NAME}». Puoi revocarlo in ÆHub quando vuoi."
    )
    return 0


def logout(store: Optional[KeyStore]) -> int:
    from app.acp.credentials import ACP_KEY_NAME

    if store is not None and store.get(ACP_KEY_NAME):
        store.delete(ACP_KEY_NAME)
    print("Chiave dimenticata. Revoca il dispositivo in ÆHub per chiuderne anche le sessioni.")
    return 0


# ------------------------------------------------------------------ agent


async def serve(url: str, store: Optional[KeyStore], reader: BinaryIO, writer: BinaryIO) -> None:
    from app.acp.agent import AcpAgent
    from app.acp.jsonrpc import Connection

    language = os.getenv("AEHUB_ACP_LANGUAGE", "it").strip().lower()
    agent = AcpAgent(url, lambda: load_key(store), version(), language)
    connection = Connection(reader, writer, agent.handle_request, agent.handle_notification)
    agent.connection = connection
    try:
        await connection.serve()
    finally:
        await agent.shutdown()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurora (ÆHub) as an Agent Client Protocol agent")
    parser.add_argument(
        "--login", action="store_true", help="connect this computer's editors to ÆHub"
    )
    parser.add_argument("--logout", action="store_true", help="forget the saved device key")
    parser.add_argument(
        "--data-dir", help="the desktop app's data folder (default: per-user app data)"
    )
    parser.add_argument(
        "--python-packages", help="directory of dependencies installed with the Linux app"
    )
    args = parser.parse_args(argv)

    if args.python_packages:
        sys.path.insert(0, str(Path(args.python_packages).resolve()))
    sys.path.insert(0, str(BACKEND_DIR))

    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="aehub-acp: %(message)s")

    from app.acp.credentials import api_url

    url = api_url(data_dir(args.data_dir))
    store = open_store()

    if args.login or args.logout:
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        return login(url, store) if args.login else logout(store)

    # stdout is the protocol's: whatever else is printed goes to stderr.
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr
    try:
        asyncio.run(serve(url, store, reader, writer))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
