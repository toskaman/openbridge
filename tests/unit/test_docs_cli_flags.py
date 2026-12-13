import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLAG_RE = re.compile(r"--[a-z][a-z0-9-]*")
COMMAND_RE = re.compile(
    r"(?:^|[\s`])(?:openbridge(?:\s|$)|python3?\s+-m\s+(?:src\.server|src\.cli|dev\.start_local_meta|dev\.start_glimmer))")
SOURCE_FLAG_RE = re.compile(r"add_argument\(\s*'(--[a-z][a-z0-9-]*)'")
DOCS = ("README.md", "README.fr.md", "docs/QUICKSTART.md")


def cli_flags():
    from src.cli import build_parser
    flags = set()

    def walk(parser):
        for action in parser._actions:
            flags.update(o for o in action.option_strings if o.startswith("--"))
            choices = getattr(action, "choices", None)
            if isinstance(choices, dict):
                for sub in choices.values():
                    if hasattr(sub, "_actions"):
                        walk(sub)

    walk(build_parser())
    return flags


def source_flags():
    # src.server.main and the two dev launchers build their parser inside a function,
    # so their flags are read from the add_argument literals instead of --help output.
    flags = set()
    for rel in ("src/server.py", "dev/start_local_meta.py", "dev/start_glimmer.py"):
        flags.update(SOURCE_FLAG_RE.findall((ROOT / rel).read_text(encoding="utf-8")))
    return flags


def documented_flags(text):
    found = set()
    for line in text.splitlines():
        if COMMAND_RE.search(line):
            found.update(FLAG_RE.findall(line))
    return found


class DocsCliFlagsTest(unittest.TestCase):
    def test_detector_only_keeps_openbridge_command_lines(self):
        sample = "\n".join([
            "Run `openbridge --json doctor` to check.",
            "python -m src.server --host 127.0.0.1 --port 18765",
            "python -m dev.start_local_meta --pull-model",
            "docker run --rm ghcr.io/toskaman/openbridge:latest",
            "Some prose about the --magical flag that is not a command.",
        ])
        self.assertEqual(documented_flags(sample),
                         {"--json", "--host", "--port", "--pull-model"})

    def test_documented_flags_exist(self):
        accepted = cli_flags() | source_flags() | {"--help"}
        for rel in DOCS:
            documented = documented_flags((ROOT / rel).read_text(encoding="utf-8"))
            missing = sorted(documented - accepted)
            self.assertEqual(missing, [], f"{rel} documents unknown flags: {missing}")
