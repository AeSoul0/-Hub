#!/usr/bin/env bash
# @file desktop/scripts/smoke_fedora.sh
# @description Launch the installed RPM in a disposable Fedora desktop session.
set -euo pipefail

export DISPLAY=:99
export XDG_RUNTIME_DIR="$HOME/run"
export AEHUB_DESKTOP_PORT=3002
export AEHUB_DATA_DIR="$HOME/aehub-data"
# The container's seccomp profile blocks WebKit's nested namespace sandbox.
# Leave WebKit's sandbox enabled in the installed app on Fedora.
export WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1
install -d -m 700 "$XDG_RUNTIME_DIR"
printf '%s' 'disposable-ci-keyring' | gnome-keyring-daemon --unlock >/dev/null

Xvfb "$DISPLAY" -screen 0 1280x800x24 -nolisten tcp &
display_pid=$!
trap 'kill "$display_pid" 2>/dev/null || true' EXIT
for attempt in $(seq 1 30); do
    if xdpyinfo >/dev/null 2>&1; then break; fi
    sleep 1
done
xdpyinfo >/dev/null

openbox --sm-disable >"$HOME/openbox.log" 2>&1 &
wm_pid=$!
trap 'kill "$wm_pid" "$display_pid" 2>/dev/null || true' EXIT
for attempt in $(seq 1 30); do
    if wmctrl -m >/dev/null 2>&1; then break; fi
    sleep 1
done
wmctrl -m >/dev/null

aehub-desktop >"$HOME/aehub-smoke.log" 2>&1 &
app_pid=$!
trap 'kill "$app_pid" "$wm_pid" "$display_pid" 2>/dev/null || true' EXIT

origin=http://127.0.0.1:$AEHUB_DESKTOP_PORT
for attempt in $(seq 1 150); do
    if curl --silent --fail --max-time 2 "$origin/health" >/dev/null; then break; fi
    if ! kill -0 "$app_pid" 2>/dev/null; then break; fi
    sleep 1
done

if ! curl --silent --fail --max-time 5 "$origin/health" >/dev/null; then
    cat "$HOME/aehub-smoke.log"
    find "$HOME" -name engine.log -type f -exec tail -n 50 {} \;
    exit 1
fi

window=$(xdotool search --onlyvisible --limit 1 --name '^ÆHub$')
curl --silent --fail --max-time 5 "$origin/" >"$HOME/aehub-index.html"
grep -qi '<html' "$HOME/aehub-index.html"
test -s "$AEHUB_DATA_DIR/pgdata/postmaster.pid"

# Ask the window manager to close ÆHub, the same request as the title-bar X.
wmctrl -ic "$window"
for attempt in $(seq 1 40); do
    if ! kill -0 "$app_pid" 2>/dev/null; then break; fi
    sleep 1
done
if kill -0 "$app_pid" 2>/dev/null; then
    cat "$HOME/aehub-smoke.log"
    printf '%s\n' 'The app stayed open after the window close request.' >&2
    exit 1
fi
trap 'kill "$wm_pid" "$display_pid" 2>/dev/null || true' EXIT
if ! wait "$app_pid"; then
    cat "$HOME/aehub-smoke.log"
    printf '%s\n' 'The app exited with an error after the window close request.' >&2
    exit 1
fi
if curl --silent --fail --max-time 2 "$origin/health" >/dev/null; then
    printf '%s\n' 'The API is still running after the app closed.' >&2
    exit 1
fi
test ! -e "$AEHUB_DATA_DIR/pgdata/postmaster.pid"
printf '%s\n' 'Installed desktop window opened and closed normally, including API and PostgreSQL shutdown.'
