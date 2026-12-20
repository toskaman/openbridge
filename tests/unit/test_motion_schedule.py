"""Unit tests for voice/text motion sensor scheduling (`src.runtime.motion_schedule`)."""
from datetime import datetime
from pathlib import Path
import tempfile
import unittest

from src.runtime import motion_schedule as ms


class TestMotionScheduleParsing(unittest.TestCase):
    def test_french_overnight_quiet_window(self):
        op = ms.parse_schedule_command("Le détecteur ne doit pas fonctionner de 22h à 7h")
        self.assertEqual(op["op"], "add_quiet_window")
        self.assertEqual(op["start"], "22:00")
        self.assertEqual(op["end"], "07:00")
        self.assertEqual(op["days"], [])

    def test_french_voice_spoken_hours_and_minutes(self):
        op = ms.parse_schedule_command("le capteur de mouvement ne marche pas de vingt-deux heures trente à sept heures")
        self.assertEqual(op["op"], "add_quiet_window")
        self.assertEqual(op["start"], "22:30")
        self.assertEqual(op["end"], "07:00")

    def test_midnight_and_noon(self):
        op = ms.parse_schedule_command("pas de détecteur entre minuit et midi")
        self.assertEqual(op["op"], "add_quiet_window")
        self.assertEqual(op["start"], "00:00")
        self.assertEqual(op["end"], "12:00")

    def test_weekend_and_weekdays_fr_en(self):
        op_we = ms.parse_schedule_command("désactive le détecteur le samedi et le dimanche")
        self.assertEqual(op_we["op"], "add_quiet_days")
        self.assertEqual(op_we["days"], [5, 6])

        op_only_wk = ms.parse_schedule_command("détecteur actif du lundi au vendredi uniquement")
        self.assertEqual(op_only_wk["op"], "set_quiet_days")
        self.assertEqual(op_only_wk["days"], [5, 6])

        op_en = ms.parse_schedule_command("motion sensor must not run from 10pm to 6:30am on weekdays")
        self.assertEqual(op_en["op"], "add_quiet_window")
        self.assertEqual(op_en["start"], "22:00")
        self.assertEqual(op_en["end"], "06:30")
        self.assertEqual(op_en["days"], [0, 1, 2, 3, 4])

    def test_enable_disable_show_clear_delay(self):
        self.assertEqual(ms.parse_schedule_command("désactive le détecteur"), {"op": "set_enabled", "enabled": False, "lang": "fr"})
        self.assertEqual(ms.parse_schedule_command("réactive le détecteur"), {"op": "set_enabled", "enabled": True, "lang": "fr"})
        self.assertEqual(ms.parse_schedule_command("quel est le planning du détecteur ?"), {"op": "show", "lang": "fr"})
        self.assertEqual(ms.parse_schedule_command("supprime le planning du détecteur"), {"op": "clear", "lang": "fr"})
        self.assertEqual(ms.parse_schedule_command("détecteur éteint après 30 secondes")["off_delay_s"], 30.0)
        self.assertEqual(ms.parse_schedule_command("délai détecteur après 2 minutes")["off_delay_s"], 120.0)

    def test_unrelated_commands_return_none(self):
        for q in ("Allume Lumière Salon", "Éteins les deux douilles", "Démarre l'aspirateur", "Quelle heure est-il ?"):
            self.assertIsNone(ms.parse_schedule_command(q), msg=q)


class TestMotionScheduleEvaluationAndPersistence(unittest.TestCase):
    def test_overnight_window_boundaries(self):
        sched = {
            "enabled": True,
            "quiet_windows": [{"start": "22:00", "end": "07:00", "days": []}],
            "quiet_days": [],
        }
        # Mon 2026-12-21
        self.assertTrue(ms.is_allowed(sched, datetime(2026, 12, 21, 21, 59))[0])
        self.assertFalse(ms.is_allowed(sched, datetime(2026, 12, 21, 22, 0))[0])
        self.assertFalse(ms.is_allowed(sched, datetime(2026, 12, 22, 6, 59))[0])
        self.assertTrue(ms.is_allowed(sched, datetime(2026, 12, 22, 7, 0))[0])

    def test_day_scoped_overnight_window(self):
        # Quiet Fri night 22:00 -> Sat 08:00 only
        sched = {
            "enabled": True,
            "quiet_windows": [{"start": "22:00", "end": "08:00", "days": [4]}],
            "quiet_days": [],
        }
        # Thu 2026-12-24 23:00 allowed
        self.assertTrue(ms.is_allowed(sched, datetime(2026, 12, 24, 23, 0))[0])
        # Fri 2026-12-25 22:30 blocked
        self.assertFalse(ms.is_allowed(sched, datetime(2026, 12, 25, 22, 30))[0])
        # Sat 2026-12-26 07:30 blocked (spillover from Fri)
        self.assertFalse(ms.is_allowed(sched, datetime(2026, 12, 26, 7, 30))[0])
        # Sat 2026-12-26 08:00 allowed
        self.assertTrue(ms.is_allowed(sched, datetime(2026, 12, 26, 8, 0))[0])
        # Sat 2026-12-26 23:00 allowed
        self.assertTrue(ms.is_allowed(sched, datetime(2026, 12, 26, 23, 0))[0])

    def test_quiet_days_and_active_window_and_atomic_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "motion_schedule.json"
            s1, msg1 = ms.apply_schedule_op(
                ms.parse_schedule_command("le détecteur ne doit pas fonctionner de 23h à 6h"),
                path=p,
            )
            self.assertEqual(len(s1["quiet_windows"]), 1)
            self.assertIn("23:00", msg1)
            # Second edit writes .prev.json backup
            s2, _ = ms.apply_schedule_op(
                ms.parse_schedule_command("désactive le détecteur le dimanche"),
                path=p,
            )
            self.assertEqual(s2["quiet_days"], [6])
            self.assertTrue(p.with_suffix(".prev.json").exists())
            # Sun 2026-12-20 blocked
            self.assertFalse(ms.is_allowed(ms.load_schedule(p), datetime(2026, 12, 20, 14, 0))[0])
            # Active window only: 18:00-23:00 mon-fri
            s3, _ = ms.apply_schedule_op(
                ms.parse_schedule_command("détecteur uniquement de 18h à 23h en semaine"),
                path=p,
            )
            self.assertTrue(ms.is_allowed(s3, datetime(2026, 12, 21, 18, 0))[0])
            self.assertTrue(ms.is_allowed(s3, datetime(2026, 12, 21, 19, 0))[0])
            self.assertTrue(ms.is_allowed(s3, datetime(2026, 12, 21, 22, 59))[0])
            self.assertFalse(ms.is_allowed(s3, datetime(2026, 12, 21, 0, 0))[0])
            self.assertFalse(ms.is_allowed(s3, datetime(2026, 12, 21, 12, 0))[0])
            self.assertFalse(ms.is_allowed(s3, datetime(2026, 12, 21, 17, 59))[0])
            self.assertFalse(ms.is_allowed(s3, datetime(2026, 12, 21, 23, 0))[0])
            self.assertFalse(ms.is_allowed(s3, datetime(2026, 12, 26, 19, 0))[0])
            # Clear resets to 24/7
            s4, _ = ms.apply_schedule_op(ms.parse_schedule_command("supprime le planning du détecteur"), path=p)
            self.assertTrue(ms.is_allowed(s4, datetime(2026, 12, 26, 3, 0))[0])


if __name__ == "__main__":
    unittest.main()
