#!/bin/sh
# OpenBridge uninstaller for Linux and macOS (demo edition installs).
#
#   curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.sh | sh
#   curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.sh | sh -s -- --purge-data
#
# What it does, and nothing else:
#   1. removes the installed application folder ($OB_HOME, default
#      ~/.local/share/openbridge);
#   2. removes the openbridge and openbridge-server launchers ($OB_BIN, default
#      ~/.local/bin).
# Your data (~/.local/share/OpenBridge: pairings, settings, logs) is KEPT, so a
# reinstall picks up where you left off. Pass --purge-data to remove it too.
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

rm -rf "$OB_HOME"
say "removed $OB_HOME"
rm -f "$OB_BIN/openbridge" "$OB_BIN/openbridge-server"
say "removed launchers from $OB_BIN"

if [ "$PURGE_DATA" = "1" ]; then
    rm -rf "$DATA_DIR"
    say "removed your OpenBridge data too: $DATA_DIR"
else
    say "your data stays in $DATA_DIR (pass --purge-data to remove it too)"
fi
say "done. The full edition from source is removed by deleting its clone folder. Project: https://github.com/$REPO"
