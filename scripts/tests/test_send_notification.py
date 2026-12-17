import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "send_notification.py"
SPEC = importlib.util.spec_from_file_location("send_notification", SCRIPT)
notification = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(notification)


class NotificationTests(unittest.TestCase):
    def test_summarize_and_message(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / "catalog.json").write_text(json.dumps({
                "records": {
                    "a": {"title": "New paper", "first_seen": "2026-12-17"},
                    "b": {"title": "Old paper", "first_seen": "2026-12-10"},
                }
            }), encoding="utf-8")
            (output / "novedades.md").write_text(
                "# Rastreo\nReferencias nuevas: 1.",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"TODAY": "2026-12-17"}):
                records, new_titles, report = notification.summarize(output)

            message = notification.build_message(
                "fernando@brewgold.es",
                "fernando@brewgold.es",
                "https://github.com/BrewGold/Doctorado-densimetro/actions/runs/1",
                records,
                new_titles,
                report,
            )
            self.assertEqual(len(records), 2)
            self.assertEqual(new_titles, ["New paper"])
            self.assertIn("1 referencias nuevas", message["Subject"])
            self.assertIn("New paper", message.get_content())


if __name__ == "__main__":
    unittest.main()
