"""
@file backend/app/workers/wasi_runner.py
@description The child process that runs one piece of Python in WebAssembly
(ADR-095): CPython built for WASI, on wasmtime.

Started by `wasi_python.runner_command` as `python -I wasi_runner.py <runtime>
<scratch> <seconds> <memory MB>`, with the code on stdin. It imports nothing
of ÆHub (it runs with -I, outside the package), only the standard library and
wasmtime. What the guest can reach:

- the standard library, read-only, at /lib;
- one empty scratch folder, at /tmp, made and removed by the parent;
- nothing else: no other file of the computer, no network (WASI preview 1 has
  no sockets), no processes, no environment of the host;
- at most <memory MB> of memory, and <seconds> of time: past it the guest is
  interrupted (exit 124). The parent also kills this process on its timeout
  and caps what it prints, as for a container.

The compiled module is kept next to the runtime (`python.cwasm`), keyed by
wasmtime's version, so a call after the first does not compile again.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Any, List

# Exit codes the parent reads: as for a container.
TIMED_OUT = 124
NO_RUNTIME = 127
# The scratch folder as the guest sees it: a path inside WebAssembly, never the host's.
GUEST_TMP = "/tmp"  # nosec B108 - a path inside the WebAssembly guest, never the host one
GUEST_ENV = [
    ("PYTHONHOME", "/"),
    ("PYTHONDONTWRITEBYTECODE", "1"),
    ("PYTHONUNBUFFERED", "1"),
    ("PYTHONIOENCODING", "utf-8"),
    ("HOME", GUEST_TMP),
    ("TMPDIR", GUEST_TMP),
]


def guest_argv(code: str) -> List[str]:
    """The guest's command line: isolated mode, the code as -c."""
    return ["python", "-I", "-c", code]


def _module(wasmtime: Any, engine: Any, runtime: Path) -> Any:
    """The compiled module: from the cache when it matches this wasmtime, else compiled and kept."""
    from importlib.metadata import version

    cached = runtime / f"python-{version('wasmtime')}.cwasm"
    if cached.is_file():
        try:
            return wasmtime.Module.deserialize_file(engine, str(cached))
        except Exception:  # noqa: BLE001 - a stale or broken cache is compiled again
            cached.unlink(missing_ok=True)
    module = wasmtime.Module.from_file(engine, str(runtime / "python.wasm"))
    try:
        partial = cached.with_suffix(".part")
        partial.write_bytes(module.serialize())
        partial.replace(cached)
    except OSError:
        pass  # a read-only runtime folder: compile every time
    return module


def run(runtime: Path, scratch: Path, seconds: float, memory_mb: int, code: str) -> int:
    """Run `code` in the guest; return its exit code."""
    try:
        import wasmtime
    except ImportError:
        print("Sandbox Error: wasmtime is not installed.", file=sys.stderr)
        return NO_RUNTIME
    if not (runtime / "python.wasm").is_file() or not (runtime / "lib").is_dir():
        print("Sandbox Error: the Python runtime is missing.", file=sys.stderr)
        return NO_RUNTIME

    config = wasmtime.Config()
    config.epoch_interruption = True
    engine = wasmtime.Engine(config)
    module = _module(wasmtime, engine, runtime)

    linker = wasmtime.Linker(engine)
    linker.define_wasi()
    store = wasmtime.Store(engine)
    store.set_limits(memory_size=memory_mb * 1024 * 1024)
    store.set_epoch_deadline(1)

    wasi = wasmtime.WasiConfig()
    wasi.argv = guest_argv(code)
    wasi.env = GUEST_ENV
    wasi.preopen_dir(str(runtime / "lib"), "/lib", fs_mutable=False)
    wasi.preopen_dir(str(scratch), GUEST_TMP)
    wasi.inherit_stdout()
    wasi.inherit_stderr()
    store.set_wasi(wasi)

    def deadline() -> None:
        time.sleep(seconds)
        engine.increment_epoch()

    threading.Thread(target=deadline, name="wasi-deadline", daemon=True).start()
    instance = linker.instantiate(store, module)
    start = instance.exports(store)["_start"]
    if not isinstance(start, wasmtime.Func):
        print("Sandbox Error: the Python runtime has no entry point.", file=sys.stderr)
        return NO_RUNTIME
    try:
        start(store)
    except wasmtime.ExitTrap as exited:
        return int(exited.code)
    except wasmtime.Trap as trap:
        if trap.trap_code == wasmtime.TrapCode.INTERRUPT:
            print("Execution timed out.", file=sys.stderr)
            return TIMED_OUT
        print(f"Sandbox Error: the code stopped ({trap.trap_code}).", file=sys.stderr)
        return 1
    return 0


def main(argv: List[str]) -> int:
    if len(argv) != 5:
        print("usage: wasi_runner.py <runtime> <scratch> <seconds> <memory MB>", file=sys.stderr)
        return 2
    runtime, scratch, seconds, memory_mb = (
        Path(argv[1]),
        Path(argv[2]),
        float(argv[3]),
        int(argv[4]),
    )
    code = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    sys.stdout.flush()
    return run(runtime, scratch, seconds, memory_mb, code)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
