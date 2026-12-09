"""The Tuya guide's DP tables mirror the adapter's allowlisted profile."""
import unittest
from pathlib import Path

from src.adapters import tuya_local as t

ROOT = Path(__file__).resolve().parents[2]
DOCS = (
    ROOT / "docs" / "TUYA_LOCAL.md",
    ROOT / "docs" / "TUYA_LOCAL.fr.md",
)
PROFILE = t.PROFILES["tuya-vacuum-v1"]


def table_rows(text):
    return [line for line in text.splitlines() if line.startswith("| ")]


class TuyaDocs(unittest.TestCase):
    def test_reported_dps_and_units_match(self):
        for path in DOCS:
            rows = table_rows(path.read_text(encoding="utf-8"))
            for dp, name in PROFILE["read"].items():
                row = next((line for line in rows if line.startswith(f"| {dp} | `{name}` |")), None)
                self.assertIsNotNone(row, f"{path.name}: missing DP {dp} / {name}")
                unit = PROFILE["units"].get(name)
                expected = f"| `{unit}` |" if unit else "| — |"
                self.assertIn(expected, row, f"{path.name}: wrong unit for {name}")

    def test_writable_settings_match(self):
        for path in DOCS:
            rows = table_rows(path.read_text(encoding="utf-8"))
            for setting, (dp, values) in PROFILE["writable"].items():
                row = next((line for line in rows if line.startswith(f"| `{setting}` | {dp} |")), None)
                self.assertIsNotNone(row, f"{path.name}: missing reversible setting {setting}")
                for value in values:
                    self.assertIn(f"`{value}`", row, f"{path.name}: missing value {value} for {setting}")

    def test_typed_commands_match(self):
        for path in DOCS:
            rows = table_rows(path.read_text(encoding="utf-8"))
            for command, (dp, values) in PROFILE["commands"].items():
                row = next((line for line in rows if line.startswith(f"| `{command}` | {dp} |")), None)
                self.assertIsNotNone(row, f"{path.name}: missing command {command}")
                for value in values:
                    rendered = "true" if value is True else "false" if value is False else str(value)
                    self.assertIn(f"`{rendered}`", row, f"{path.name}: missing value {rendered} for {command}")

    def test_expected_status_claims_match(self):
        for path in DOCS:
            text = path.read_text(encoding="utf-8")
            for statuses in PROFILE["expect_status"].values():
                for status in statuses or ():
                    self.assertIn(f"`{status}`", text, f"{path.name}: missing status {status}")


if __name__ == "__main__":
    unittest.main()
