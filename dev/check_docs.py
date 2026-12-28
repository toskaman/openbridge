"""Documentation quality gate: language pairs, links, images, encoding and defaults.

Run ``python -m dev.check_docs`` after changing documentation. The same checks
run in ``tests.unit.test_docs_bilingual``. English is the canonical language;
French pages live next to their English source as ``<name>.fr.md``.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GITHUB = ROOT / ".github"
MANIFEST = DOCS / "translations.json"

# Historical evidence and generated/archival material keep their original
# bytes and links. They are still reachable from the French documentation index.
EXCLUDED_PARTS = {
    "archive",
    "audits",
    "benchmark",
    "coordination",
    "concepts",
    "contracts",
    "evaluation",
    "evidence",
    "forge",
    "internal",
    "jury",
    "release",
}

# Local working folders that are not part of the published documentation set:
# drafts under review, preview builders and scratch pages. They have no entry in
# the translation manifest.
LOCAL_ONLY_PARTS = {
    "readme-review",
}

LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
# Tags may hold a '>' inside a quoted attribute value, and HTML allows
# unquoted attribute values, so the tag scan is quote-aware.
TAG = re.compile(r"<(?:[a-zA-Z][\w:-]*)(?:\"[^\"]*\"|'[^']*'|[^>\"'])*>", re.I)
TAG_NAME = re.compile(r"<([a-zA-Z][\w:-]*)")
SRC_ATTR = re.compile(
    r"(?<![\w:-])src\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'=<>`]+))", re.I
)
SRCSET_ATTR = re.compile(
    r"(?<![\w:-])srcset\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'=<>`]+))", re.I
)
FENCE = re.compile(r"^```", re.M)
HEADING = re.compile(r"^(#{1,6})\s+", re.M)
MOJIBAKE = ("Ã", "Â", "â€", "�")
# French pages that intentionally have no structural English pair. The source
# is still English, but the French file is a reading summary, not a translation.
STANDALONE_FRENCH = {
    "CHANGELOG.fr.md",
    "docs/HARDWARE_TEST_MATRIX_GUIDE.fr.md",
    "docs/partners/engo/README.fr.md",
}
EXPLICIT_ANCHOR = re.compile(r"<a\s+id=[\"']([^\"']+)", re.I)
HEADING_TEXT = re.compile(r"^#{1,6}\s+(.+)$", re.M)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def pairs() -> list[dict[str, str]]:
    if not MANIFEST.exists():
        return []
    return json.loads(read(MANIFEST)).get("pairs", [])


def current_docs() -> list[Path]:
    """Markdown pages whose links are checked in the normal documentation set."""
    paths = [p for p in DOCS.rglob("*.md") if not (set(p.parts) & EXCLUDED_PARTS)]
    paths += [p for p in ROOT.glob("*.md") if p.is_file()]
    if GITHUB.is_dir():
        paths += [
            p for p in GITHUB.glob("*.md")
            if p.is_file() and p.name != "PULL_REQUEST_TEMPLATE.md"
        ]
    return sorted(set(paths))


def slug(text: str) -> str:
    """Approximate GitHub's heading anchor for a Markdown heading."""
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    # GitHub turns each space into its own hyphen: "A × B" gives "a--b", so runs of spaces must not collapse.
    return re.sub(r"\s", "-", text)


def anchors(path: Path) -> set[str]:
    text = re.sub(r"```.*?```", "", read(path), flags=re.S)
    found = set(EXPLICIT_ANCHOR.findall(text))
    found.update(slug(m.group(1)) for m in HEADING_TEXT.finditer(text))
    return found


def check_links() -> list[str]:
    errors: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}
    for page in current_docs():
        text = re.sub(r"```.*?```", "", read(page), flags=re.S)
        for target in LINK.findall(text):
            target = target.strip().strip("<>")
            if target.startswith(("http://", "https://", "mailto:", "tel:")):
                continue
            if target.startswith("#"):
                destination = page
                fragment = target[1:]
            else:
                path, _, fragment = target.partition("#")
                path = path.split("?", 1)[0]
                if not path:
                    continue
                destination = (page.parent / path).resolve()
            if not destination.exists():
                errors.append(f"{page.relative_to(ROOT)}: broken link {target}")
                continue
            if not fragment or destination.suffix.lower() != ".md":
                continue
            if set(destination.relative_to(ROOT).parts) & EXCLUDED_PARTS:
                continue
            known = anchor_cache.setdefault(destination, anchors(destination))
            if fragment not in known:
                errors.append(f"{page.relative_to(ROOT)}: broken anchor {target}")
    return errors


def attribute(match: re.Match[str]) -> str:
    return next(group for group in match.groups() if group is not None)


def srcset_urls(value: str) -> list[str]:
    """Split a srcset like HTML does: a comma inside a URL stays in the URL."""
    urls: list[str] = []
    position = 0
    while position < len(value):
        while position < len(value) and (value[position].isspace() or value[position] == ","):
            position += 1
        start = position
        while position < len(value) and not value[position].isspace():
            position += 1
        token = value[start:position]
        url = token.rstrip(",")
        if url:
            urls.append(url)
        if token.endswith(","):
            continue
        while position < len(value) and value[position] != ",":
            position += 1
    return urls


def check_html_media() -> list[str]:
    """Check local ``<img src>`` and ``srcset`` paths in both root READMEs."""
    errors: list[str] = []
    for page in (ROOT / "README.md", ROOT / "README.fr.md"):
        if not page.exists():
            continue
        text = re.sub(r"```.*?```", "", read(page), flags=re.S)
        sources: list[str] = []
        for tag in TAG.finditer(text):
            name = TAG_NAME.match(tag.group(0))
            if name and name.group(1).lower() == "img":
                src = SRC_ATTR.search(tag.group(0))
                if src:
                    sources.append(attribute(src))
            sources += [
                url
                for match in SRCSET_ATTR.finditer(tag.group(0))
                for url in srcset_urls(attribute(match))
            ]
        for source in sources:
            target = source.strip().strip("<>")
            if target.startswith("//") or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target):
                continue
            target = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not target:
                continue
            if not (page.parent / target).resolve().is_file():
                errors.append(f"{page.relative_to(ROOT)}: broken image {source}")
    return errors


def check_pairs() -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for entry in pairs():
        en = ROOT / entry["en"]
        fr = ROOT / entry["fr"]
        if not en.exists():
            errors.append(f"{entry['en']}: missing English source")
            continue
        if not fr.exists():
            errors.append(f"{entry['fr']}: missing French translation")
            continue
        key = en.as_posix()
        if key in seen:
            errors.append(f"{key}: duplicate pair")
            continue
        seen.add(key)
        en_text = read(en)
        fr_text = read(fr)
        # The root README is HTML-first (logo and title) and already carries
        # its English/French switch in the header; all Markdown pages use the
        # explicit banner. A wrong English banner is never accepted.
        banner_ok = fr_text.startswith("> **Français**") or (
            fr.name == "README.fr.md"
            and fr_text.lstrip().startswith("<")
            and "<h1" in fr_text
            and "> **English**" not in fr_text
        )
        if not banner_ok:
            errors.append(f"{entry['fr']}: missing French banner")
        if en.name not in fr_text[:1200]:
            errors.append(f"{entry['fr']}: banner does not link the English source")
        if fr.name not in en_text[:1600]:
            errors.append(f"{entry['en']}: no visible link to {fr.name}")
        if [len(m.group(1)) for m in HEADING.finditer(en_text)] != [
            len(m.group(1)) for m in HEADING.finditer(fr_text)
        ]:
            errors.append(f"{entry['fr']}: heading levels differ from English")
        if len(FENCE.findall(en_text)) != len(FENCE.findall(fr_text)):
            errors.append(f"{entry['fr']}: code fence count differs from English")
        for char in MOJIBAKE:
            if char in fr_text:
                errors.append(f"{entry['fr']}: corrupted character {char!r}")
    return errors


def check_manifest_coverage() -> list[str]:
    """Every French page must either be a declared pair or a known summary."""
    errors: list[str] = []
    listed = {entry["fr"] for entry in pairs()}
    for page in sorted(ROOT.rglob("*.fr.md")):
        if ".neon_artifacts" in page.parts or "__pycache__" in page.parts:
            continue
        if set(page.parts) & LOCAL_ONLY_PARTS:
            continue
        relative = page.relative_to(ROOT).as_posix()
        if relative in STANDALONE_FRENCH:
            continue
        source = page.with_name(page.name[:-6] + ".md")
        if not source.exists():
            errors.append(f"{relative}: missing English source")
        elif relative not in listed:
            errors.append(f"{relative}: French page is not listed in translations.json")
    return errors


def check_default_language() -> list[str]:
    errors: list[str] = []
    checks = (
        ("README.md", "README.fr.md", "README.md"),
        ("README.fr.md", "README.md", "README.fr.md"),
        ("docs/README.md", "README.fr.md", "docs/README.md"),
        ("docs/README.fr.md", "README.md", "docs/README.fr.md"),
        ("docs/README.md", "LANGUAGE.md", "docs/README.md"),
    )
    for page, needle, label in checks:
        path = ROOT / page
        if not path.exists() or needle not in read(path):
            errors.append(f"{label}: missing {needle}")
    return errors


def check_all() -> list[str]:
    return (
        check_links()
        + check_html_media()
        + check_pairs()
        + check_manifest_coverage()
        + check_default_language()
    )


def main() -> int:
    errors = check_all()
    if errors:
        print("Documentation checks failed:")
        for error in errors:
            print(" -", error)
        return 1
    print(
        f"Documentation OK: {len(pairs())} English/French pairs, links, images "
        "and defaults checked."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
