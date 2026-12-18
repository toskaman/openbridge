#!/bin/sh
# OpenBridge one-command installer for Linux and macOS (demo edition).
#
#   curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.sh | sh
#
# What it does, and nothing else:
#   1. finds Python 3.12 or newer (it never installs Python for you; it tells you how if none is found);
#   2. downloads the source archive of the latest OpenBridge release from GitHub (or OB_VERSION);
#   3. unpacks it into ~/.local/share/openbridge/app (OB_HOME to change), marked as the demo edition;
#   4. writes two small launchers, ~/.local/bin/openbridge and ~/.local/bin/openbridge-server (OB_BIN to change);
#   5. runs the offline demo once to check the install (no device, no model, no network needed).
# Nothing runs as root, no system file is touched, no service is started.
#
# Options (environment variables):
#   OB_VERSION=v0.7.0     install this release tag instead of the latest one
#   OB_SOURCE_DIR=/path   install from a local checkout instead of downloading (used by CI)
#   OB_HOME, OB_BIN       install and launcher directories
#   OB_SKIP_DEMO=1        do not run the offline demo at the end
#   OB_ALLOW_UNVERIFIED=1 allow fallback to unverified tag archive when .sha256 release asset is absent
#
# Uninstall: curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.sh | sh
#            (removes the application folder and launchers; your data in ~/.local/share/OpenBridge
#            stays unless --purge-data is passed).
set -eu

REPO="toskaman/openbridge"
OB_HOME="${OB_HOME:-$HOME/.local/share/openbridge}"
OB_BIN="${OB_BIN:-$HOME/.local/bin}"
APP="$OB_HOME/app"

say() { printf '%s\n' "OpenBridge installer: $*"; }
die() { printf '%s\n' "OpenBridge installer: $*" >&2; exit 1; }

# 1. Python 3.12+
PY=""
for cand in python3.14 python3.13 python3.12 python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
        PY="$(command -v "$cand")"
        break
    fi
done
if [ -z "$PY" ]; then
    die "Python 3.12 or newer is required and was not found.
  Linux: install python3 (3.12+) with your package manager, e.g. 'sudo apt install python3' on Ubuntu 24.04.
  macOS: 'brew install python@3.14', or the installer from https://www.python.org/downloads/
  Then run this command again."
fi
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
    command -v curl >/dev/null 2>&1 || die "curl is required"
    command -v tar >/dev/null 2>&1 || die "tar is required"
    TAG="${OB_VERSION:-}"
    if [ -z "$TAG" ]; then
        # The web redirect to the latest release, never api.github.com: the API
        # rate-limits shared runner addresses with a 403 (seen on macos-15).
        EFFECTIVE="$(curl -fsSL -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest")" \
            || die "could not read the latest release from GitHub (set OB_VERSION=vX.Y.Z to choose one)"
        TAG="${EFFECTIVE##*/tag/}"
    fi
    case "$TAG" in
        ""|*[!A-Za-z0-9._-]*) die "unexpected release tag: $TAG" ;;
    esac
    printf '%s\n' "$TAG" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+([-.][A-Za-z0-9.]+)?$' \
        || die "unexpected release tag: $TAG"
    ASSET="OpenBridge-Source.tar.gz"
    BASE_URL="https://github.com/$REPO/releases/download/$TAG"
    say "downloading OpenBridge $TAG"
    if curl -fsSL "$BASE_URL/$ASSET" -o "$TMP/$ASSET" \
        && curl -fsSL "$BASE_URL/$ASSET.sha256" -o "$TMP/$ASSET.sha256"; then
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
    elif [ "${OB_ALLOW_UNVERIFIED:-0}" = "1" ]; then
        say "warning: release asset or .sha256 missing for $TAG; falling back to unverified tag archive (OB_ALLOW_UNVERIFIED=1)"
        curl -fsSL "https://github.com/$REPO/archive/refs/tags/$TAG.tar.gz" -o "$TMP/openbridge.tar.gz" \
            || die "download failed for $TAG"
        tar -xzf "$TMP/openbridge.tar.gz" -C "$TMP"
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
rm -rf "$OB_HOME/app.new"
mkdir -p "$OB_HOME/app.new"
for item in src config LICENSE LICENSES README.md README.fr.md CHANGELOG.md pyproject.toml; do
    if [ -e "$SRC/$item" ]; then cp -R "$SRC/$item" "$OB_HOME/app.new/"; fi
done
if [ -f "$SRC/.github/SECURITY.md" ]; then cp "$SRC/.github/SECURITY.md" "$OB_HOME/app.new/SECURITY.md"; fi
mkdir -p "$OB_HOME/app.new/docs/evidence"
if [ -d "$SRC/docs/schemas" ]; then cp -R "$SRC/docs/schemas" "$OB_HOME/app.new/docs/"; fi
if [ -f "$SRC/docs/evidence/demo-replay-s5-s5b.json" ]; then
    cp "$SRC/docs/evidence/demo-replay-s5-s5b.json" "$OB_HOME/app.new/docs/evidence/"
fi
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
    name="${pair%%:*}"; module="${pair#*:}"
    cat > "$OB_BIN/$name" <<EOF
#!/bin/sh
# OpenBridge launcher written by install.sh (demo edition). Remove this file to uninstall.
# -P: never let a src/ folder in the current directory shadow the installed application.
PYTHONPATH="$APP\${PYTHONPATH:+:\$PYTHONPATH}" exec "$PY" -P -m $module "\$@"
EOF
    chmod +x "$OB_BIN/$name"
done
say "commands: $OB_BIN/openbridge and $OB_BIN/openbridge-server"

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
            */zsh|zsh) RC_FILE="~/.zshrc" ;;
            */bash|bash) RC_FILE="~/.bashrc" ;;
            *) RC_FILE="~/.profile" ;;
        esac
        say "add $OB_BIN to your PATH, e.g.: echo 'export PATH=\"$OB_BIN:\$PATH\"' >> $RC_FILE"
        ;;
esac
say "done. Start the app with 'openbridge-server', then open http://127.0.0.1:18765
  This is the demo edition: public models only. For a local AI model: install Ollama, then
  'ollama pull llama3.2:3b-instruct-q4_K_M'. The full edition runs from source: https://github.com/$REPO"
