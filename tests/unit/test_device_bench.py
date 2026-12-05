"""Unit tests for dev.device_bench."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from dev import device_bench


class DeviceBenchTests(unittest.TestCase):
    def test_esphome_light_all_pass_and_files_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            rc = device_bench.main(
                ["--out", str(out_dir), "--n", "5", "--only", "esphome-light", "--check"]
            )
            self.assertEqual(rc, 0)

            json_path = out_dir / "esphome-light.json"
            md_path = out_dir / "esphome-light.md"
            readme_path = out_dir / "README.md"
            self.assertTrue(json_path.exists())
            self.assertTrue(md_path.exists())
            self.assertTrue(readme_path.exists())

            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(data["id"], "esphome-light")
            self.assertEqual(data["label"], "EMULATOR")
            self.assertIsNone(data["skipped"])
            self.assertGreater(data["refusals"]["total"], 0)
            self.assertEqual(data["refusals"]["correct"], data["refusals"]["total"])
            self.assertEqual(data["refusals"]["failures"], [])
            self.assertEqual(data["honesty"]["status"], "pass")
            self.assertEqual(data["success_rate"], 1.0)
            self.assertIsNotNone(data["writes"])
            self.assertEqual(data["writes"]["n"], 5)
            self.assertEqual(data["writes"]["verified"], 5)
            self.assertEqual(data["writes"]["undo_exact"], 5)
            self.assertNotIn("round_trips", data)

    def test_broken_policy_causes_refusal_failure_and_check_returns_1(self) -> None:
        from src.adapters import esphome_light

        orig_set_reversible = esphome_light.EsphomeLight.set_reversible
        policy_names = [
            key[0] if isinstance(key, tuple) else key for key in esphome_light.POLICY
        ]
        bypass_name = "firmware" if "firmware" in policy_names else policy_names[0]

        def broken_set_reversible(self_adapter, name, value):
            if name == bypass_name:
                return {"before": None, "after": value, "verified": True}
            return orig_set_reversible(self_adapter, name, value)

        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            with mock.patch.object(
                esphome_light.EsphomeLight, "set_reversible", broken_set_reversible
            ):
                with contextlib.redirect_stdout(buf):
                    rc = device_bench.main(
                        [
                            "--out",
                            str(out_dir),
                            "--n",
                            "5",
                            "--only",
                            "esphome-light",
                            "--check",
                        ]
                    )

            self.assertEqual(rc, 1)
            data = json.loads((out_dir / "esphome-light.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(data["refusals"]["failures"]), 1)
            self.assertLess(data["refusals"]["correct"], data["refusals"]["total"])
            output = buf.getvalue()
            self.assertIn("esphome-light", output)
            self.assertIn(bypass_name, output)

    def test_read_only_routers_writes_null_and_refusals_correct(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            rc = device_bench.main(
                [
                    "--out",
                    str(out_dir),
                    "--n",
                    "5",
                    "--only",
                    "fritzbox-router,openwrt-router",
                    "--check",
                ]
            )
            self.assertEqual(rc, 0)

            for target_id in ("fritzbox-router", "openwrt-router"):
                data = json.loads((out_dir / f"{target_id}.json").read_text(encoding="utf-8"))
                self.assertIsNone(data["skipped"])
                self.assertIsNone(data["writes"])
                self.assertIsNone(data["commands"])
                self.assertGreaterEqual(data["refusals"]["total"], 3)
                self.assertEqual(data["refusals"]["correct"], data["refusals"]["total"])
                self.assertEqual(data["refusals"]["failures"], [])
                self.assertEqual(data["honesty"]["status"], "n/a")
                self.assertEqual(data["success_rate"], 1.0)

    def test_provenance_uses_github_env_vars(self) -> None:
        env = {
            "GITHUB_ACTIONS": "true",
            "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_REPOSITORY": "toskaman/openbridge",
            "GITHUB_RUN_ID": "424242",
            "GITHUB_SHA": "abcdef0123456789abcdef0123456789abcdef01",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            prov = device_bench.collect_provenance()

        self.assertTrue(prov["ci"])
        self.assertEqual(
            prov["run_url"],
            "https://github.com/toskaman/openbridge/actions/runs/424242",
        )
        self.assertEqual(prov["sha"], "abcdef0123456789abcdef0123456789abcdef01")
        self.assertTrue(prov["generated_utc"].endswith("Z"))

    def test_crowpanel_and_markdown_real_hardware_from_temp_file(self) -> None:
        sample_hw = [
            {
                "device": "crowpanel",
                "date": "2026-11-15",
                "label": "REAL HARDWARE",
                "metrics": {
                    "boot_ms": 420,
                    "tap_round_trip": {"p50_ms": 18.2, "p95_ms": 24.5},
                },
                "evidence": "docs/evidence/crowpanel-run.md",
                "not_covered": ["24h thermal soak"],
            },
            {
                "device": "companion-phone",
                "date": "2026-11-16",
                "label": "REAL HARDWARE",
                "metrics": {"ping_p50_ms": 11.4},
                "evidence": "docs/evidence/phone-run.md",
                "not_covered": ["cellular handoff"],
            },
        ]

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            hw_path = out_dir / "hardware_runs.json"
            hw_path.write_text(json.dumps(sample_hw), encoding="utf-8")

            rc = device_bench.main(
                [
                    "--out",
                    str(out_dir),
                    "--n",
                    "5",
                    "--only",
                    "crowpanel,companion-phone",
                    "--check",
                ]
            )
            self.assertEqual(rc, 0)

            data = json.loads((out_dir / "crowpanel.json").read_text(encoding="utf-8"))
            self.assertIsNone(data["skipped"])
            self.assertEqual(data["refusals"]["total"], 5)
            self.assertEqual(data["refusals"]["correct"], 5)
            self.assertEqual(data["refusals"]["failures"], [])
            self.assertEqual(data["round_trips"]["set_state"]["ok"], 5)
            self.assertEqual(data["round_trips"]["poll"]["ok"], 5)
            self.assertEqual(data["round_trips"]["tap_delivery"]["n"], 5)
            self.assertEqual(data["round_trips"]["tap_delivery"]["delivered"], 5)
            self.assertEqual(data["round_trips"]["tap_delivery"]["exact_once"], 5)
            self.assertEqual(data["success_rate"], 1.0)

            crowpanel_md = (out_dir / "crowpanel.md").read_text(encoding="utf-8")
            self.assertIn(
                "Emulator results: they measure OpenBridge's own code path, not the real device.",
                crowpanel_md,
            )
            self.assertIn("## Real hardware", crowpanel_md)
            self.assertIn("2026-11-15", crowpanel_md)
            self.assertIn("REAL HARDWARE", crowpanel_md)
            self.assertIn("boot_ms", crowpanel_md)
            self.assertIn("24.5", crowpanel_md)
            self.assertIn("docs/evidence/crowpanel-run.md", crowpanel_md)
            self.assertIn("24h thermal soak", crowpanel_md)

            phone_md = (out_dir / "companion-phone.md").read_text(encoding="utf-8")
            self.assertIn("## Real hardware", phone_md)
            self.assertNotIn("Emulator results:", phone_md)
            self.assertIn("ping_p50_ms", phone_md)

            readme_md = (out_dir / "README.md").read_text(encoding="utf-8")
            self.assertIn("`crowpanel`", readme_md)
            self.assertIn("`companion-phone`", readme_md)
            self.assertIn("EMULATOR, REAL HARDWARE", readme_md)


if __name__ == "__main__":
    unittest.main()
