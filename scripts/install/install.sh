#!/bin/sh
# OpenBridge one-command installer for Linux and macOS (demo edition).
#
#   curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.sh | sh
#
# What it does, and nothing else:
#   1. finds Python 3.12 or newer; if none exists (Ubuntu 22.04, Debian 12, Mint 21...),
#      downloads a standalone user-space Python into $OB_HOME/python (no sudo, SHA-256 verified);
#   2. downloads the source archive of the latest OpenBridge release from GitHub (or OB_VERSION) and checks its
#      SHA-256; when that release has no such file yet, installs the last release whose content this script knows;
#   3. unpacks it into ~/.local/share/openbridge/app (OB_HOME to change), marked as the demo edition;
#   4. writes two small launchers, ~/.local/bin/openbridge and ~/.local/bin/openbridge-server (OB_BIN to change),
#      an application-menu entry, and adds $OB_BIN to your shell PATH;
#   5. runs the offline demo once to check the install (no device, no model, no network needed);
#   6. starts the server, waits until the UI answers, and opens your browser (OB_NO_LAUNCH=1 to skip).
# Nothing runs as root and no system file is touched.
#
# Options (environment variables):
#   OB_VERSION=v0.8.0     install this release tag instead of the latest one
#   OB_SOURCE_DIR=/path   install from a local checkout instead of downloading (used by CI)
#   OB_HOME, OB_BIN       install and launcher directories
#   OB_SKIP_DEMO=1        do not run the offline demo at the end
#   OB_ALLOW_UNVERIFIED=1 with OB_VERSION: accept the tag archive of a release that has no .sha256 file
#   OB_DRY_RUN=1          print the plan and exit without changing anything
#   OB_NO_PATH=1          do not append $OB_BIN to your shell profile
#   OB_NO_LAUNCH=1        do not start the server / open the browser at the end
#   OB_PYTHON_STANDALONE=1 prefer the downloaded standalone Python even if a system one exists
#   OB_PBS_VERSION, OB_PBS_PYTHON  standalone Python release pin (default 20250712 / 3.13.5)
#
# Uninstall: curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.sh | sh
#            (stops the server, removes the application, its launchers, menu entry and PATH line; your data in
#            ~/.local/share/OpenBridge stays unless --purge-data is passed).
set -eu

REPO="toskaman/openbridge"
OB_HOME="${OB_HOME:-$HOME/.local/share/openbridge}"
OB_BIN="${OB_BIN:-$HOME/.local/bin}"
APP="$OB_HOME/app"
ASSET="OpenBridge-Source.tar.gz"
# The release published before $ASSET existed, with the fingerprint of its files (see fingerprint below).
# It keeps this command working while a new release is still uploading its files.
KNOWN_TAG="v0.7.0"
KNOWN_FINGERPRINT="4ac548dcc0f157b12976a67af0dd0067eb91e2d618098799b16b7b5ccd27fa64"

say() { printf '%s\n' "OpenBridge installer: $*"; }
die() { printf '%s\n' "OpenBridge installer: $*" >&2; exit 1; }

dl() { # dl <url> <out>: download with retries; curl preferred, wget fallback.
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 3 --retry-delay 2 --connect-timeout 15 -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then
        wget -q --tries=3 -O "$2" "$1"
    else
        die "curl or wget is required to download; install one (e.g. 'sudo apt install curl'), then run this command again"
    fi
}

is_server() { # is_server <pid>: true when that process is an OpenBridge server (/proc on Linux, ps on macOS).
    case "${1:-}" in ""|*[!0-9]*) return 1 ;; esac
    if [ -r "/proc/$1/cmdline" ]; then tr '\0' ' ' < "/proc/$1/cmdline" | grep -q 'src\.server'
    else ps -p "$1" -o command= 2>/dev/null | grep -q 'src\.server'; fi
}

fingerprint() { # fingerprint <folder>: one SHA-256 over the path and SHA-256 of every file.
    "$PY" -I - "$1" <<'EOF'
import hashlib, os, sys
root, total = sys.argv[1], hashlib.sha256()
for path in sorted(os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/') for d, _, files in os.walk(root) for f in files):
    with open(os.path.join(root, path), 'rb') as data:
        total.update(path.encode() + b'\0' + hashlib.sha256(data.read()).digest())
print(total.hexdigest())
EOF
}

# 1. Python 3.12+: system first, then a previously downloaded standalone copy,
#    then an automatic user-space standalone download (no sudo, no apt).
PY=""
py_ok() { [ -n "$1" ] && [ -x "$1" ] && "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; }
if [ "${OB_PYTHON_STANDALONE:-0}" != "1" ]; then
    for cand in python3.14 python3.13 python3.12 python3 python; do
        if command -v "$cand" >/dev/null 2>&1 && py_ok "$(command -v "$cand")"; then
            PY="$(command -v "$cand")"
            break
        fi
    done
fi
if [ -z "$PY" ]; then
    for cand in "$OB_HOME/python/bin/python3.13" "$OB_HOME/python/bin/python3.12" "$OB_HOME/python/bin/python3"; do
        if py_ok "$cand"; then PY="$cand"; break; fi
    done
fi

if [ "${OB_DRY_RUN:-0}" = "1" ]; then
    say "dry run: python=${PY:-standalone-download} home=$OB_HOME bin=$OB_BIN app=$APP version=${OB_VERSION:-latest} source=$([ -n "${OB_SOURCE_DIR:-}" ] && printf '%s' "$OB_SOURCE_DIR" || printf '%s' download)"
    say "dry run: would download (SHA-256 verified), unpack to $APP, write launchers + menu entry, append PATH, run the offline demo, start the server and verify the UI. Nothing was changed."
    exit 0
fi

if [ -z "$PY" ]; then
    PBS_VERSION="${OB_PBS_VERSION:-20250712}"
    PBS_PY="${OB_PBS_PYTHON:-3.13.5}"
    case "$(uname -s)-$(uname -m)" in
        Linux-x86_64|Linux-amd64) PBS_ARCH="x86_64-unknown-linux-gnu" ;;
        Linux-aarch64|Linux-arm64) PBS_ARCH="aarch64-unknown-linux-gnu" ;;
        Darwin-x86_64) PBS_ARCH="x86_64-apple-darwin" ;;
        Darwin-arm64|Darwin-aarch64) PBS_ARCH="aarch64-apple-darwin" ;;
        *) die "Python 3.12 or newer is required and was not found, and no standalone build exists for $(uname -s)-$(uname -m). Install python3 (3.12+) with your package manager (e.g. 'sudo apt install python3' on Ubuntu 24.04+), then run this command again." ;;
    esac
    PBS_NAME="cpython-${PBS_PY}+${PBS_VERSION}-${PBS_ARCH}-install_only.tar.gz"
    PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_VERSION}/${PBS_NAME}"
    say "Python 3.12 or newer not found: downloading standalone Python ${PBS_PY} into $OB_HOME/python (user account only, no sudo)..."
    mkdir -p "$OB_HOME"
    dl "$PBS_URL" "$OB_HOME/.pbs.tar.gz" || die "standalone Python download failed (check your internet connection, then run this command again)"
    dl "https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_VERSION}/SHA256SUMS" "$OB_HOME/.SHA256SUMS" || die "could not download SHA256SUMS for the standalone Python"
    EXPECTED_PBS="$(awk -v f="$PBS_NAME" '$2 == f { print tolower($1) }' "$OB_HOME/.SHA256SUMS")"
    [ -n "$EXPECTED_PBS" ] || die "standalone Python checksum entry not found in SHA256SUMS"
    if command -v sha256sum >/dev/null 2>&1; then ACTUAL_PBS="$(sha256sum "$OB_HOME/.pbs.tar.gz" | awk '{ print tolower($1) }')"
    elif command -v shasum >/dev/null 2>&1; then ACTUAL_PBS="$(shasum -a 256 "$OB_HOME/.pbs.tar.gz" | awk '{ print tolower($1) }')"
    else die "sha256sum or shasum is required to verify the standalone Python"; fi
    [ "$EXPECTED_PBS" = "$ACTUAL_PBS" ] || die "SHA-256 mismatch for standalone Python: refused"
    say "SHA-256 verified ($ACTUAL_PBS)"
    rm -rf "$OB_HOME/python.new"
    mkdir -p "$OB_HOME/python.new"
    tar -xzf "$OB_HOME/.pbs.tar.gz" -C "$OB_HOME/python.new" || die "could not unpack the standalone Python"
    rm -rf "$OB_HOME/python"
    # The install_only tarball wraps everything in a top-level python/ folder.
    if [ -d "$OB_HOME/python.new/python" ]; then
        mv "$OB_HOME/python.new/python" "$OB_HOME/python"
        rm -rf "$OB_HOME/python.new"
    else
        mv "$OB_HOME/python.new" "$OB_HOME/python"
    fi
    rm -f "$OB_HOME/.pbs.tar.gz" "$OB_HOME/.SHA256SUMS"
    for cand in "$OB_HOME/python/bin/python3.13" "$OB_HOME/python/bin/python3"; do
        if py_ok "$cand"; then PY="$cand"; break; fi
    done
fi
py_ok "$PY" || die "Python 3.12 or newer is required but was not found (see above). You can also install it from https://www.python.org/downloads/ then run this command again."
say "using $("$PY" -c 'import sys; print(sys.version.split()[0])') at $PY"

# 2. Source
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if [ -n "${OB_SOURCE_DIR:-}" ]; then
    [ -f "$OB_SOURCE_DIR/src/cli.py" ] || die "OB_SOURCE_DIR does not look like an OpenBridge checkout: $OB_SOURCE_DIR"
    say "installing from the local checkout $OB_SOURCE_DIR"
    SRC="$OB_SOURCE_DIR"
    TAG="local"
else
    command -v tar >/dev/null 2>&1 || die "tar is required"
    TAG="${OB_VERSION:-}"
    if [ -z "$TAG" ]; then
        # The web redirect to the latest release, never api.github.com: the API
        # rate-limits shared runner addresses with a 403 (seen on macos-15).
        if command -v curl >/dev/null 2>&1; then
            EFFECTIVE="$(curl -fsSL -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest")" \
                || die "could not read the latest release from GitHub (set OB_VERSION=vX.Y.Z to choose one)"
        elif command -v wget >/dev/null 2>&1; then
            EFFECTIVE="$(wget -q --server-response --max-redirect=0 -O /dev/null "https://github.com/$REPO/releases/latest" 2>&1 | grep -i '^  location:' | tail -n 1 | awk '{ print $2 }' | tr -d '\r')"
            [ -n "$EFFECTIVE" ] || die "could not read the latest release from GitHub (set OB_VERSION=vX.Y.Z to choose one)"
        else
            die "curl or wget is required to download OpenBridge (set OB_VERSION=vX.Y.Z and install curl, then run this command again)"
        fi
        TAG="${EFFECTIVE##*/tag/}"
    fi
    case "$TAG" in
        ""|*[!A-Za-z0-9._-]*) die "unexpected release tag: $TAG" ;;
    esac
    if ! printf '%s\n' "$TAG" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+([-.][A-Za-z0-9.]+)?$'; then
        [ -z "${OB_VERSION:-}" ] || die "unexpected release tag: $TAG"
        say "the latest release on GitHub ($TAG) is not an OpenBridge core release: installing $KNOWN_TAG"
        TAG="$KNOWN_TAG"
    fi
    BASE_URL="https://github.com/$REPO/releases/download/$TAG"
    say "downloading OpenBridge $TAG"
    if dl "$BASE_URL/$ASSET" "$TMP/$ASSET" \
        && dl "$BASE_URL/$ASSET.sha256" "$TMP/$ASSET.sha256"; then
        EXPECTED="$(awk 'NR==1 {print tolower($1)}' "$TMP/$ASSET.sha256")"
        printf '%s\n' "$EXPECTED" | grep -Eq '^[0-9a-f]{64}$' \
            || die "invalid SHA-256 checksum format for $ASSET"
        if command -v sha256sum >/dev/null 2>&1; then
            ACTUAL="$(sha256sum "$TMP/$ASSET" | awk '{print tolower($1)}')"
        elif command -v shasum >/dev/null 2>&1; then
            ACTUAL="$(shasum -a 256 "$TMP/$ASSET" | awk '{print tolower($1)}')"
        else
            die "sha256sum or shasum is required to verify $ASSET"
        fi
        [ "$EXPECTED" = "$ACTUAL" ] \
            || die "SHA-256 mismatch for $ASSET (expected $EXPECTED, got $ACTUAL): refused"
        say "SHA-256 verified ($ACTUAL)"
        tar -xzf "$TMP/$ASSET" -C "$TMP"
    elif [ "${OB_ALLOW_UNVERIFIED:-0}" = "1" ] && [ -n "${OB_VERSION:-}" ]; then
        say "warning: release asset or .sha256 missing for $TAG; falling back to unverified tag archive (OB_ALLOW_UNVERIFIED=1)"
        dl "https://github.com/$REPO/archive/refs/tags/$TAG.tar.gz" "$TMP/openbridge.tar.gz" \
            || die "download failed for $TAG"
        tar -xzf "$TMP/openbridge.tar.gz" -C "$TMP"
    elif [ -z "${OB_VERSION:-}" ] || [ "$TAG" = "$KNOWN_TAG" ]; then
        [ "$TAG" = "$KNOWN_TAG" ] || say "$TAG has no $ASSET yet (its files may still be uploading): installing $KNOWN_TAG instead. Run this command again later to update."
        TAG="$KNOWN_TAG"
        rm -f "$TMP/$ASSET" "$TMP/$ASSET.sha256"
        dl "https://github.com/$REPO/archive/refs/tags/$TAG.tar.gz" "$TMP/openbridge.tar.gz" \
            || die "download failed for $TAG (check your internet connection, then run this command again)"
        mkdir "$TMP/known"
        tar -xzf "$TMP/openbridge.tar.gz" -C "$TMP/known" || die "could not unpack $TAG"
        ACTUAL="$(fingerprint "$TMP/known/openbridge-${TAG#v}")"
        [ "$ACTUAL" = "$KNOWN_FINGERPRINT" ] \
            || die "the content of $TAG is not the one this installer knows (expected $KNOWN_FINGERPRINT, got $ACTUAL): refused"
        say "content of $TAG verified ($ACTUAL)"
        mv "$TMP/known/openbridge-${TAG#v}" "$TMP/openbridge-${TAG#v}"
    else
        die "download or SHA-256 checksum missing for $TAG (set OB_ALLOW_UNVERIFIED=1 only for older pre-asset releases)"
    fi
    SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d -name 'openbridge-*' | head -n 1)"
    if [ -z "$SRC" ] && [ -f "$TMP/src/cli.py" ]; then
        SRC="$TMP"
    fi
    [ -n "$SRC" ] && [ -f "$SRC/src/cli.py" ] || die "the downloaded archive does not contain OpenBridge"
fi

# 3. Install the application (code, configuration and text docs; no tests, Companion sources or media)
mkdir -p "$OB_HOME"
# Stop a server from a previous install first (pidfile-checked, never a blind pkill).
if [ -f "$OB_HOME/server.pid" ]; then
    OLD_PID="$(cat "$OB_HOME/server.pid" 2>/dev/null || true)"
    if is_server "$OLD_PID"; then
        say "stopping running OpenBridge (pid $OLD_PID) to update it"
        kill "$OLD_PID" 2>/dev/null || true
        n=0
        while [ $n -lt 20 ] && kill -0 "$OLD_PID" 2>/dev/null; do sleep 0.25; n=$((n + 1)); done
        kill -9 "$OLD_PID" 2>/dev/null || true
    fi
    rm -f "$OB_HOME/server.pid"
fi
rm -rf "$OB_HOME/app.new"
mkdir -p "$OB_HOME/app.new"
for item in src config LICENSE LICENSES README.md README.fr.md CHANGELOG.md pyproject.toml; do
    if [ -e "$SRC/$item" ]; then cp -R "$SRC/$item" "$OB_HOME/app.new/"; fi
done
if [ -f "$SRC/.github/SECURITY.md" ]; then cp "$SRC/.github/SECURITY.md" "$OB_HOME/app.new/SECURITY.md"; fi
mkdir -p "$OB_HOME/app.new/docs/evidence"
# The documentation the application reads: interface schemas, help tutorials, the recorded demo replay.
for item in schemas tutorials INSTALL_FACTS.json TROUBLESHOOTING.md TROUBLESHOOTING.fr.md evidence/demo-replay-s5-s5b.json; do
    if [ -e "$SRC/docs/$item" ]; then cp -R "$SRC/docs/$item" "$OB_HOME/app.new/docs/$item"; fi
done
find "$OB_HOME/app.new" -name '__pycache__' -type d -prune -exec rm -rf {} +
printf 'demo\n' > "$OB_HOME/app.new/EDITION"
printf '{"source": "%s", "installer": "install.sh"}\n' "$TAG" > "$OB_HOME/app.new/BUILD.json"
rm -rf "$OB_HOME/app.old"
if [ -d "$APP" ]; then mv "$APP" "$OB_HOME/app.old"; fi
mv "$OB_HOME/app.new" "$APP"
rm -rf "$OB_HOME/app.old"
say "installed into $APP"

# 4. Launchers
mkdir -p "$OB_BIN"
for pair in "openbridge:src.cli" "openbridge-server:src.server"; do
    name="${pair%%:*}"; module="${pair#*:}"; note=""
    # The server notes its process id, so an update or uninstall.sh can stop it, however it was started.
    if [ "$name" = "openbridge-server" ]; then
        note="old=\$(cat \"$OB_HOME/server.pid\" 2>/dev/null || true); if [ -z \"\$old\" ] || ! kill -0 \"\$old\" 2>/dev/null; then echo \$\$ 2>/dev/null > \"$OB_HOME/server.pid\" || true; fi"
    fi
    cat > "$OB_BIN/$name" <<EOF
#!/bin/sh
# OpenBridge launcher written by install.sh (demo edition). uninstall.sh removes it.
$note
# -P: never let a src/ folder in the current directory shadow the installed application.
PYTHONPATH="$APP\${PYTHONPATH:+:\$PYTHONPATH}" exec "$PY" -P -m $module "\$@"
EOF
    chmod +x "$OB_BIN/$name"
done
say "commands: $OB_BIN/openbridge and $OB_BIN/openbridge-server"

# Application-menu entry (GNOME/KDE/...), so a novice never needs a terminal again.
if [ "$(uname -s)" != "Darwin" ]; then
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/openbridge.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=OpenBridge
Comment=OpenBridge server (demo edition)
Exec=$OB_BIN/openbridge-server
Icon=applications-internet
Terminal=false
Categories=Network;Utility;
EOF
chmod +x "$HOME/.local/share/applications/openbridge.desktop" 2>/dev/null || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
say "menu entry: ~/.local/share/applications/openbridge.desktop"
fi

# 5. Check
if [ "${OB_SKIP_DEMO:-0}" != "1" ]; then
    say "running the offline demo (no device needed)"
    OUT="$("$OB_BIN/openbridge" demo 2>&1)" || { printf '%s\n' "$OUT"; die "the offline demo failed"; }
    printf '%s\n' "$OUT" | grep -q 'DEMO_COMPLETE' || { printf '%s\n' "$OUT"; die "the offline demo did not complete"; }
    say "offline demo: DEMO_COMPLETE"
fi

case ":$PATH:" in
    *":$OB_BIN:"*) ;;
    *)
        case "${SHELL:-}" in
            */zsh|zsh) RC_FILE="$HOME/.zshrc" ;;
            */bash|bash) RC_FILE="$HOME/.bashrc" ;;
            *) RC_FILE="$HOME/.profile" ;;
        esac
        if [ "${OB_NO_PATH:-0}" != "1" ]; then
            if ! grep -qF "# OpenBridge installer" "$RC_FILE" 2>/dev/null; then
                printf '\n# OpenBridge installer (install.sh)\nexport PATH="%s:$PATH"\n' "$OB_BIN" >> "$RC_FILE" 2>/dev/null || true
                say "added $OB_BIN to your PATH in $RC_FILE (open a new terminal to use 'openbridge')"
            fi
        else
            say "add $OB_BIN to your PATH, e.g.: echo 'export PATH=\"$OB_BIN:\$PATH\"' >> $RC_FILE"
        fi
        ;;
esac

# 6. Start + verify the UI really answers (unless OB_NO_LAUNCH=1).
if [ "${OB_NO_LAUNCH:-0}" != "1" ]; then
    mkdir -p "$OB_HOME/logs"
    say "starting the OpenBridge server (log: $OB_HOME/logs/server.log)..."
    nohup "$OB_BIN/openbridge-server" >> "$OB_HOME/logs/server.log" 2>&1 </dev/null &
    echo $! > "$OB_HOME/server.pid"
    READY=0
    n=0
    while [ $n -lt 100 ]; do
        kill -0 "$(cat "$OB_HOME/server.pid" 2>/dev/null)" 2>/dev/null || break
        if "$PY" -c "import urllib.request; urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:18765/api/session', timeout=1).close()" >/dev/null 2>&1; then
            # The answer may come from another OpenBridge on that port: ours then stops within a second.
            sleep 1
            if kill -0 "$(cat "$OB_HOME/server.pid" 2>/dev/null)" 2>/dev/null; then READY=1; fi
            break
        fi
        sleep 0.3
        n=$((n + 1))
    done
    if [ "$READY" != "1" ]; then
        say "the server did not become ready; last log lines:" >&2
        tail -n 20 "$OB_HOME/logs/server.log" >&2 2>/dev/null || true
        die "OpenBridge server failed to start (full log: $OB_HOME/logs/server.log)"
    fi
    say "UI_READY url=http://127.0.0.1:18765 pid=$(cat "$OB_HOME/server.pid")"
    if [ "$(uname -s)" = "Darwin" ]; then
        (open "http://127.0.0.1:18765" >/dev/null 2>&1 &) || true
        say "OpenBridge is running. Next time: run 'openbridge-server', then open http://127.0.0.1:18765."
    else
        if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null 2>&1; then
            (xdg-open "http://127.0.0.1:18765" >/dev/null 2>&1 &) || true
        fi
        say "OpenBridge is running. Next time: click 'OpenBridge' in your application menu, or run 'openbridge-server'."
    fi
else
    say "start it any time with 'openbridge-server', then open http://127.0.0.1:18765"
fi

say "done. The app is at http://127.0.0.1:18765
  This is the demo edition: public models only. For a local AI model: install Ollama, then
  'ollama pull llama3.2:3b-instruct-q4_K_M'. The full edition runs from source: https://github.com/$REPO"
