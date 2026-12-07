"""
@file scripts/make_linux_installer.py
@description Package a self-extracting ÆHub Compose installer for Linux.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import re
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATHS = ("backend", "frontend", "config", "desktop", "docker-compose.yaml", "scripts/aehub.py", "docs", "LICENSE")
INSTALLER = """#!/bin/sh
set -eu
umask 077
source_file=$0
case "$source_file" in
    */*) ;;
    *)
        if [ -f "$source_file" ]; then
            source_file="./$source_file"
        else
            source_file=$(command -v "$source_file")
        fi
        ;;
esac
target=${AEHUB_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/aehub}
bindir=${AEHUB_BIN_DIR:-$HOME/.local/bin}
case "$target" in /*) ;; *) printf '%s\\n' 'AEHUB_INSTALL_DIR must be absolute.' >&2; exit 1;; esac
case "$bindir" in /*) ;; *) printf '%s\\n' 'AEHUB_BIN_DIR must be absolute.' >&2; exit 1;; esac
installed=$target/.aehub-package-sha256
launcher=$bindir/aehub
expected=__SHA256__

if { [ -e "$launcher" ] || [ -L "$launcher" ]; } &&
   [ "$(readlink "$launcher" || true)" != "$target/scripts/aehub-linux" ]; then
    printf 'A different launcher is already installed at %s.\\n' "$launcher" >&2
    exit 1
fi

if [ -e "$target" ] || [ -L "$target" ]; then
    if [ ! -f "$installed" ] || [ "$(cat "$installed")" != "$expected" ] ||
       [ ! -x "$target/scripts/aehub-linux" ]; then
        printf 'An installation already exists at %s. Use AEHUB_INSTALL_DIR and AEHUB_BIN_DIR for a separate install.\\n' "$target" >&2
        exit 1
    fi
else
    parent=$(dirname "$target")
    mkdir -p "$parent"
    temp=$(mktemp -d "$parent/.aehub-install.XXXXXXXX")
    trap 'rm -rf -- "$temp"' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    start=$(awk '/^__AEHUB_PAYLOAD__$/ { print NR + 1; exit }' "$source_file")
    tail -n "+$start" "$source_file" > "$temp/payload.tar.gz"
    printf '%s  %s\\n' "$expected" "$temp/payload.tar.gz" | sha256sum --check --status
    mkdir "$temp/app"
    tar -xzf "$temp/payload.tar.gz" -C "$temp/app"
    printf '%s\\n' "$expected" > "$temp/app/.aehub-package-sha256"
    mv -T --no-clobber "$temp/app" "$target"
    [ ! -e "$temp/app" ] || { printf 'Install target appeared during setup.\\n' >&2; exit 1; }
fi

mkdir -p "$bindir"
if [ ! -L "$launcher" ]; then
    ln -s "$target/scripts/aehub-linux" "$launcher"
fi
printf 'ÆHub __VERSION__ installed in %s.\\n' "$target"
printf 'With Python 3, Docker Compose and your OS keyring available, run:\\n'
printf '  %s setup\\n  %s up\\n' "$launcher" "$launcher"
printf 'Then open http://localhost:3000.\\n'
exit 0
__AEHUB_PAYLOAD__
"""

LAUNCHER = b"""#!/bin/sh
set -eu
script=$(readlink -f "$0")
exec python3 "$(dirname "$script")/aehub.py" "$@"
"""


def build_payload() -> bytes:
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", *PACKAGE_PATHS], cwd=ROOT
    ).decode().split("\0")
    entries = io.BytesIO()
    with gzip.GzipFile(fileobj=entries, mode="wb", mtime=0) as compressed, tarfile.open(
        fileobj=compressed, mode="w"
    ) as archive:
        launcher = tarfile.TarInfo("scripts/aehub-linux")
        launcher.mode = 0o755
        launcher.size = len(LAUNCHER)
        archive.addfile(launcher, io.BytesIO(LAUNCHER))
        for name in sorted(set(tracked) - {""}):
            source = ROOT / name
            if not source.is_file() or source.is_symlink():
                raise ValueError(f"Package input is absent or not a regular file: {name}")
            info = archive.gettarinfo(str(source), arcname=name)
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            info.mode &= 0o755
            with source.open("rb") as stream:
                archive.addfile(info, stream)
    return entries.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?", args.version):
        parser.error("Use a version such as 1.0.0 or 1.0.0-rc.1.")
    payload = build_payload()
    digest = hashlib.sha256(payload).hexdigest()
    script = INSTALLER.replace("__SHA256__", digest).replace("__VERSION__", args.version)
    with args.output.open("xb") as installer:
        installer.write(script.encode("utf-8"))
        installer.write(payload)
    args.output.chmod(0o755)
    print(args.output)


if __name__ == "__main__":
    main()
