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

    def test_sends_through_arsys_ssl_port(self):
        message = notification.build_message(
            "fernando@brewgold.es",
            "fernando@brewgold.es",
            "https://example.org/run",
            [],
            [],
            "",
        )
        with patch.object(notification.smtplib, "SMTP_SSL") as smtp_ssl:
            server = smtp_ssl.return_value.__enter__.return_value
            notification.send_email(message, "mailbox-password", "smtp.serviciodecorreo.es", 465)

        smtp_ssl.assert_called_once()
        self.assertEqual(smtp_ssl.call_args.args[:2], ("smtp.serviciodecorreo.es", 465))
        server.login.assert_called_once_with("fernando@brewgold.es", "mailbox-password")
        server.send_message.assert_called_once_with(message)

    def test_uses_starttls_for_alternate_port(self):
        message = notification.build_message(
            "fernando@brewgold.es",
            "fernando@brewgold.es",
            "https://example.org/run",
            [],
            [],
            "",
        )
        with patch.object(notification.smtplib, "SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value
            notification.send_email(message, "mailbox-password", "smtp.example.org", 587)

        smtp.assert_called_once()
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("fernando@brewgold.es", "mailbox-password")


if __name__ == "__main__":
    unittest.main()
