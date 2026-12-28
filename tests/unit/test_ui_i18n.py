"""Unit tests verifying UI i18n integrity and engine-agnostic AI wording."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FR_JSON = ROOT / "src" / "ui" / "i18n" / "fr.json"
INDEX_HTML = ROOT / "src" / "ui" / "index.html"
APP_JS = ROOT / "src" / "ui" / "app.js"
COMMAND_CENTER_JS = ROOT / "src" / "ui" / "command_center.js"
SHELL_JS = ROOT / "src" / "ui" / "shell.js"


class TestUiI18n(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fr_data = json.loads(FR_JSON.read_text(encoding="utf-8"))
        cls.strings = cls.fr_data["strings"]
        cls.patterns = cls.fr_data["patterns"]

    def test_fr_json_structure_and_patterns(self):
        self.assertIsInstance(self.strings, dict)
        self.assertIsInstance(self.patterns, list)
        self.assertGreater(len(self.strings), 0)
        for key, value in self.strings.items():
            self.assertIsInstance(key, str)
            self.assertIsInstance(value, str)
            self.assertTrue(value.strip(), f"Empty translation for key: {key!r}")
        for entry in self.patterns:
            self.assertEqual(len(entry), 2)
            pattern, replacement = entry
            self.assertIsInstance(pattern, str)
            self.assertIsInstance(replacement, str)
            re.compile(pattern)

    def test_updated_ai_strings_present_in_fr_json(self):
        expected = {
            "AI Assistant": "Assistant IA",
            "Ask AI": "Demander à l'IA",
            "Open AI Assistant": "Ouvrir l'assistant IA",
            "Ask in plain words. OpenBridge (or your active AI model) proposes, checks safety rules, and nothing runs until you approve.": "Demandez avec vos mots. OpenBridge (ou votre modèle IA actif) propose, vérifie les règles de sécurité, et rien ne s'exécute sans votre accord.",
            "Ask AI for a plan": "Demander un plan à l'IA",
            "Put a control on another device. Your active AI model can propose; OpenBridge validates; you preview and approve; the device confirms. Nothing is installed before your approval.": "Placez un contrôle sur un autre appareil. Votre modèle IA actif peut proposer, OpenBridge valide, vous prévisualisez et approuvez, l'appareil confirme. Rien n'est installé avant votre accord.",
            "AI advice": "Conseil IA",
            "AI evidence review": "Analyse IA des preuves",
            "Request AI advice": "Demander un conseil IA",
            "Ask AI what to do next": "Demander à l'IA quoi faire",
            "Record a voice command (local STT)": "Enregistrer une commande vocale (dictée locale)",
            "Local AI model unavailable": "Modèle IA local indisponible",
            "Visual screen check": "Vérification visuelle d'écran",
            "AI diagnosis": "Diagnostic IA",
            "This PC (local STT)": "Ce PC (dictée locale)",
        }
        for en, fr in expected.items():
            self.assertIn(en, self.strings)
            self.assertEqual(self.strings[en], fr)

    def test_dom_ids_preserved_and_stale_meta_copy_removed(self):
        html = INDEX_HTML.read_text(encoding="utf-8")
        for preserved in (
            'id="meta-advice"',
            'id="meta-result"',
            'id="agent-plan"',
            'id="agent-result"',
            'id="assistant"',
            'id="i-meta"',
            'meta-panel',
            'meta-line',
        ):
            self.assertIn(preserved, html)

        for stale in (
            "Meta AI Assistant",
            "Ask Meta for a plan",
            "Request Meta advice",
            "Ask Meta what to do next",
            "Meta evidence review",
            "Meta proposes, OpenBridge checks it",
            "Meta can propose; OpenBridge validates",
        ):
            self.assertNotIn(stale, html)

        app_js = APP_JS.read_text(encoding="utf-8")
        for stale in (
            "local Meta review",
            "ask Meta for a plan",
            "local Meta model",
            "Requesting local Meta",
            "Meta request blocked or failed:",
        ):
            self.assertNotIn(stale, app_js)

        cmd_js = COMMAND_CENTER_JS.read_text(encoding="utf-8")
        for stale in ("local Meta STT", "Meta model unavailable", "Meta AI will find or learn a way"):
            self.assertNotIn(stale, cmd_js)

        shell_js = SHELL_JS.read_text(encoding="utf-8")
        for updated in ("Ask AI", "AI diagnosis", "Visual screen check", "This PC (local STT)"):
            self.assertIn(updated, shell_js)

    def test_e2e_selectors_match_html_labels(self):
        html = INDEX_HTML.read_text(encoding="utf-8")
        self.assertIn(">Request AI advice<", html)
        self.assertIn(">Ask AI for a plan<", html)

        meta_smoke = (ROOT / "tests" / "e2e" / "meta_ui_smoke.py").read_text(encoding="utf-8")
        self.assertIn("Request AI advice", meta_smoke)
        self.assertIn("Requesting local AI", meta_smoke)
        self.assertIn("AI request blocked or failed:", meta_smoke)

        agent_smoke = (ROOT / "tests" / "e2e" / "agent_physical_smoke.py").read_text(encoding="utf-8")
        self.assertIn("Ask AI for a plan", agent_smoke)

        offline_smoke = (ROOT / "tests" / "e2e" / "offline_smoke.py").read_text(encoding="utf-8")
        self.assertIn("Request AI advice", offline_smoke)

        browser_smoke = (ROOT / "tests" / "e2e" / "browser_smoke.py").read_text(encoding="utf-8")
        self.assertIn("Request AI advice", browser_smoke)


if __name__ == "__main__":
    unittest.main()
