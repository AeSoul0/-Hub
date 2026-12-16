"""
@file backend/app/workers/wasi_python.py
@description Python without Docker (ADR-095): CPython built for WebAssembly
(WASI), run by wasmtime in a child process.

- **When**: only for `execute_python_code`, only when Docker cannot run it
  (not installed, or installed and stopped), and only when wasmtime is
  installed (the desktop app ships it) and AEHUB_PYTHON_WASI is not "0".
  Shell commands stay Docker-only: WASI has no shell.
- **What the code reaches**: the standard library read-only, one empty
  scratch folder, nothing else; no network, no processes; 512 MB and the
  call's timeout (`wasi_runner.py`). The host's interpreter never runs it.
- **The runtime**: the official CPython WASI build (brettcannon/
  cpython-wasi-build, the one CPython's own docs point to), one pinned
  release, checked against its SHA-256 before it is unpacked. It is
  downloaded once, on the first call, into the data folder (as the voice and
  embedding models are); a failed or tampered download leaves nothing behind.
- **No packages**: only the standard library (no pip, no numpy); the answer
  says so when an import fails.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional

from app.workers import wasi_runner

logger = logging.getLogger(__name__)

PYTHON_VERSION = "3.14.9"
WASI_SDK = "24"
RUNTIME_ARCHIVE = f"python-{PYTHON_VERSION}-wasi_sdk-{WASI_SDK}.zip"
RUNTIME_URL = f"https://github.com/brettcannon/cpython-wasi-build/releases/download/v{PYTHON_VERSION}/{RUNTIME_ARCHIVE}"
RUNTIME_SHA256 = "8de7834105edef8db8a13299e2587cf8945021dd8764f2691d83bbc25129dfa2"
# A bigger archive is not ours: the download stops there.
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_UNPACKED_BYTES = 256 * 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 120.0
MEMORY_MB = 512

NO_PACKAGES = (
    "\n[Python without Docker: only the standard library is available "
    "(no pip packages). Install Docker Desktop for packages.]"
)

_lock = Lock()


def enabled() -> bool:
    """Whether Python without Docker may be used: wasmtime is there and the owner did not turn it off."""
    if (os.getenv("AEHUB_PYTHON_WASI", "1") or "1").strip().lower() in {"0", "false", "no", "off"}:
        return False
    try:
        import wasmtime  # noqa: F401
    except ImportError:
        return False
    return True


def runtime_root() -> Path:
    """Where the runtime is kept: the data folder of the desktop app, else the user's cache."""
    data = os.getenv("AEHUB_DATA_DIR", "").strip()
    base = Path(data) if data else Path.home() / ".cache" / "aehub"
    return base / "python-wasi" / f"{PYTHON_VERSION}-{RUNTIME_SHA256[:12]}"


def runtime_ready(root: Optional[Path] = None) -> bool:
    root = root or runtime_root()
    return (root / "python.wasm").is_file() and (root / "lib").is_dir()


def _download(target: Path) -> None:
    """The archive, streamed with a size limit, then checked against its SHA-256."""
    import httpx

    digest = hashlib.sha256()
    size = 0
    with httpx.stream(
        "GET", RUNTIME_URL, follow_redirects=True, timeout=DOWNLOAD_TIMEOUT_SECONDS
    ) as answer:
        answer.raise_for_status()
        with target.open("wb") as handle:
            for block in answer.iter_bytes(1 << 20):
                size += len(block)
                if size > MAX_ARCHIVE_BYTES:
                    raise RuntimeError(
                        "the Python runtime download is larger than expected; it was not used"
                    )
                digest.update(block)
                handle.write(block)
    if digest.hexdigest() != RUNTIME_SHA256:
        raise RuntimeError(
            f"the Python runtime has SHA-256 {digest.hexdigest()}, expected {RUNTIME_SHA256}; it was not used"
        )


def unpack(archive: Path, target: Path) -> None:
    """
    Unpack only python.wasm, LICENSE and lib/: no absolute path, no "..",
    no link, within MAX_UNPACKED_BYTES.
    """
    total = 0
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            name = entry.filename.replace("\\", "/")
            parts = [part for part in name.split("/") if part]
            if not parts or name.startswith("/") or ".." in parts or ":" in parts[0]:
                raise RuntimeError(f"the Python runtime holds an unsafe path: {entry.filename!r}")
            if parts[0] not in {"python.wasm", "LICENSE", "lib"}:
                continue
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise RuntimeError(f"the Python runtime holds a link: {entry.filename!r}")
            total += entry.file_size
            if total > MAX_UNPACKED_BYTES:
                raise RuntimeError(
                    "the Python runtime unpacks to more than expected; it was not used"
                )
            destination = target.joinpath(*parts)
            if entry.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(entry) as source, destination.open("wb") as sink:
                shutil.copyfileobj(source, sink)


def ensure_runtime(download: Any = None) -> Path:
    """
    The unpacked runtime, downloaded and checked on first use. Blocking: call
    it in a thread. Raises RuntimeError with words for the owner.
    """
    root = runtime_root()
    with _lock:
        if runtime_ready(root):
            return root
        root.parent.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".partial-", dir=root.parent))
        try:
            archive = work / RUNTIME_ARCHIVE
            try:
                (download or _download)(archive)
            except RuntimeError:
                raise
            except Exception as exc:  # noqa: BLE001 - said in words: offline, a proxy, a refused download
                raise RuntimeError(
                    f"the Python runtime could not be downloaded ({type(exc).__name__})"
                ) from exc
            unpacked = work / "runtime"
            unpack(archive, unpacked)
            if not runtime_ready(unpacked):
                raise RuntimeError("the Python runtime archive has no python.wasm or lib/")
            shutil.rmtree(root, ignore_errors=True)
            unpacked.replace(root)
            logger.info("Python without Docker: runtime %s ready in %s", PYTHON_VERSION, root)
            return root
        finally:
            shutil.rmtree(work, ignore_errors=True)


def runner_command(root: Path, scratch: Path, timeout: int) -> List[str]:
    """
    The child process: this interpreter, isolated (-I), running the runner
    file; the code goes on its stdin.
    """
    return [
        sys.executable,
        "-I",
        str(Path(wasi_runner.__file__).resolve()),
        str(root),
        str(scratch),
        str(max(1, timeout)),
        str(MEMORY_MB),
    ]


def status() -> Dict[str, Any]:
    """For the Tools page: whether Python without Docker is on, and whether the runtime is already here."""
    return {
        "available": enabled(),
        "downloaded": runtime_ready(),
        "python": PYTHON_VERSION,
        "memory_mb": MEMORY_MB,
    }


__all__ = [
    "NO_PACKAGES",
    "PYTHON_VERSION",
    "RUNTIME_SHA256",
    "RUNTIME_URL",
    "enabled",
    "ensure_runtime",
    "runner_command",
    "runtime_ready",
    "runtime_root",
    "status",
    "unpack",
]
