#!/bin/sh
# OpenBridge uninstaller for Linux and macOS (demo edition installs).
#
#   curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.sh | sh -s -- --purge-data
#
# What it does, and nothing else:
#   1. stops the installed server when it is running;
#   2. removes what the installer put in $OB_HOME (default ~/.local/share/openbridge):
#      the application, its private Python and the installer's own files;
#   3. removes the openbridge and openbridge-server launchers ($OB_BIN, default
#      ~/.local/bin), the application-menu entry and the PATH line the installer added.
# Your data (~/.local/share/OpenBridge: pairings, settings, logs) is KEPT, so a
# reinstall picks up where you left off. Pass --purge-data to remove it too.
# On macOS both names are usually the same folder (the disk ignores case), so files are
# removed by name, never the whole folder.
# Nothing runs as root, no system file is touched.
set -eu

REPO="toskaman/openbridge"
OB_HOME="${OB_HOME:-$HOME/.local/share/openbridge}"
OB_BIN="${OB_BIN:-$HOME/.local/bin}"
DATA_DIR="${OB_DATA_DIR:-$HOME/.local/share/OpenBridge}"
APP="$OB_HOME/app"

say() { printf '%s\n' "OpenBridge uninstaller: $*"; }
die() { printf '%s\n' "OpenBridge uninstaller: $*" >&2; exit 1; }

PURGE_DATA=0
for arg in "$@"; do
    case "$arg" in
        --purge-data) PURGE_DATA=1 ;;
        *) die "unknown argument: $arg (only --purge-data is accepted)" ;;
    esac
done

# Refuse anything that cannot be an OpenBridge install location.
case "$OB_HOME" in
    ""|"/"|"$HOME") die "refusing to uninstall from unsafe OB_HOME: $OB_HOME" ;;
esac
case "$DATA_DIR" in
    ""|"/"|"$HOME") die "refusing to purge unsafe data dir: $DATA_DIR" ;;
esac
if [ ! -d "$APP" ] && [ ! -f "$OB_BIN/openbridge" ] && [ ! -f "$OB_BIN/openbridge-server" ]; then
    # Application already gone: a purge-only run may still remove the data.
    if [ "$PURGE_DATA" = "1" ] && [ -d "$DATA_DIR" ]; then
        rm -rf "$DATA_DIR"
        say "removed your OpenBridge data: $DATA_DIR (the application was already gone)"
        say "done. Project: https://github.com/$REPO"
        exit 0
    fi
    die "no OpenBridge install found at $OB_HOME (nothing to uninstall)"
fi
if [ -d "$APP" ] && [ ! -f "$APP/src/cli.py" ] && [ ! -f "$APP/EDITION" ]; then
    die "$APP does not look like an OpenBridge install (no src/cli.py or EDITION marker); refused"
fi

is_server() { # is_server <pid>: true when that process is an OpenBridge server (/proc on Linux, ps on macOS).
    case "${1:-}" in ""|*[!0-9]*) return 1 ;; esac
    if [ -r "/proc/$1/cmdline" ]; then tr '\0' ' ' < "/proc/$1/cmdline" | grep -q 'src\.server'
    else ps -p "$1" -o command= 2>/dev/null | grep -q 'src\.server'; fi
}
PID="$(cat "$OB_HOME/server.pid" 2>/dev/null || true)"
if is_server "$PID"; then
    kill "$PID" 2>/dev/null || true
    n=0
    while [ $n -lt 40 ] && kill -0 "$PID" 2>/dev/null; do sleep 0.25; n=$((n + 1)); done
    kill -9 "$PID" 2>/dev/null || true
    say "stopped the running server (pid $PID)"
fi

for item in app app.new app.old python python.new .pbs.tar.gz .SHA256SUMS server.pid logs/server.log; do
    rm -rf "${OB_HOME:?}/$item"
done
rmdir "$OB_HOME/logs" 2>/dev/null || true
if rmdir "$OB_HOME" 2>/dev/null; then say "removed $OB_HOME"; else say "removed the application from $OB_HOME"; fi
rm -f "$OB_BIN/openbridge" "$OB_BIN/openbridge-server"
say "removed launchers from $OB_BIN"
MENU="$HOME/.local/share/applications/openbridge.desktop"
if [ -f "$MENU" ] && grep -qF "Exec=$OB_BIN/openbridge-server" "$MENU"; then
    rm -f "$MENU"
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
    say "removed the application-menu entry"
fi
# The PATH line is removed only when it is exactly the pair of lines install.sh wrote for this $OB_BIN.
for rc in "$HOME/.zshrc" "$HOME/.bashrc" "$HOME/.profile"; do
    [ -f "$rc" ] && grep -qxF '# OpenBridge installer (install.sh)' "$rc" || continue
    TMP_RC="$(mktemp)"
    if OB_LINE="export PATH=\"$OB_BIN:\$PATH\"" awk '
        held { held = 0; if ($0 == ENVIRON["OB_LINE"]) next; print mark }
        $0 == "# OpenBridge installer (install.sh)" { mark = $0; held = 1; next }
        { print }
        END { if (held) print mark }' "$rc" > "$TMP_RC" && ! cmp -s "$rc" "$TMP_RC"; then
        cat "$TMP_RC" > "$rc"          # keeps the owner, the mode and a symbolic link
        say "removed the PATH line from $rc"
    fi
    rm -f "$TMP_RC"
done

if [ "$PURGE_DATA" = "1" ]; then
    rm -rf "$DATA_DIR"
    say "removed your OpenBridge data too: $DATA_DIR"
else
    say "your data stays in $DATA_DIR (pass --purge-data to remove it too)"
fi
say "done. The full edition from source is removed by deleting its clone folder. Project: https://github.com/$REPO"
