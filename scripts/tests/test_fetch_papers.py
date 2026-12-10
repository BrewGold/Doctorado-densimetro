import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
import urllib.parse
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "fetch_papers.py"
SPEC = importlib.util.spec_from_file_location("fetch_papers", SCRIPT)
tracker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tracker)


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "rows_per_page": 1, "max_pages_per_query": 2, "overlap_days": 14,
            "queries": [{"id": "damping", "block": "Damping", "query": "viscous damping",
                         "evidence_needed": "Damping coefficients"}],
        }
        self.catalog = {"schema_version": 1, "records": {}, "query_state": {}}
        self.item = {"DOI": "10.1234/ABC", "title": ["<i>Oscillation</i>"],
                     "published": {"date-parts": [[2020]]},
                     "abstract": "<jats:p>A &amp; B</jats:p>"}

    def test_pagination_deduplication_and_review_preservation(self):
        calls = []

        def fetch(url, mailto):
            calls.append(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query))
            return {"message": {"items": [self.item], "next-cursor": "next"}}

        self.catalog["records"]["doi:10.1234/abc"] = {
            "queries": ["other"], "review_status": "reviewed",
            "first_seen": "2026-01-01", "notes": "Human annotation"}
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(tracker.run(self.config, self.catalog, Path(directory),
                                         "2026-12-10", fetch=fetch), 0)
            record = self.catalog["records"]["doi:10.1234/abc"]
            self.assertEqual(len(self.catalog["records"]), 1)
            self.assertEqual(record["queries"], ["damping", "other"])
            self.assertEqual(record["review_status"], "reviewed")
            self.assertEqual(record["notes"], "Human annotation")
            self.assertEqual(record["abstract"], "A & B")
            self.assertNotIn("filter", calls[0])
            self.assertEqual(calls[1]["cursor"], ["next"])

    def test_incremental_overlap_and_new_query_backfill(self):
        query = self.config["queries"][0]
        previous = {"signature": tracker.query_signature(query), "date": "2026-12-10"}
        calls = []

        def fetch(url, mailto):
            calls.append(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query))
            return {"message": {"items": []}}

        tracker.fetch_query(query, self.config, previous, "2026-12-17", "", fetch)
        self.assertEqual(calls[0]["filter"],
                         ["from-index-date:2026-11-26,until-index-date:2026-12-17"])
        changed = {**query, "query": "different terms"}
        tracker.fetch_query(changed, self.config, previous, "2026-12-17", "", fetch)
        self.assertNotIn("filter", calls[1])

    def test_partial_failure_is_explicit_and_does_not_advance_state(self):
        self.config["queries"].append({
            "id": "failed", "block": "Failed", "query": "bad",
            "evidence_needed": "Something"})
        original_state = copy.deepcopy(self.catalog["query_state"])

        def fetch(url, mailto):
            if "bad" in url:
                raise urllib.error.URLError("unavailable")
            return {"message": {"items": [self.item], "next-cursor": "next"}}

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with self.assertLogs(tracker.LOGGER, level="ERROR"):
                self.assertEqual(tracker.run(self.config, self.catalog, output,
                                             "2026-12-10", fetch=fetch), 1)
            self.assertEqual(self.catalog["query_state"], original_state)
            saved = json.loads((output / "catalog.json").read_text())
            self.assertEqual(len(saved["records"]), 1)
            self.assertIn("Ejecucion parcial", (output / "novedades.md").read_text())
            self.assertIn("unavailable", (output / "novedades.md").read_text())
            draft = next((output / "evidence-drafts").glob("*.md")).read_text()
            self.assertIn("Ecuacion o resultado y pagina/seccion: pendiente.", draft)

    def test_empty_success_is_not_evidence_of_absence(self):
        def fetch(url, mailto):
            return {"message": {"items": []}}

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            self.assertEqual(tracker.run(self.config, self.catalog, output,
                                         "2026-12-10", fetch=fetch), 0)
            self.assertIn("no demuestra ausencia", (output / "novedades.md").read_text())

    def test_invalid_limits_are_rejected(self):
        self.config["rows_per_page"] = 0
        with self.assertRaises(ValueError):
            tracker.validate_config(self.config)

    def test_rate_limit_retries_are_bounded(self):
        error = urllib.error.HTTPError("https://example.org", 429, "limit",
                                       {"Retry-After": "999"}, None)
        with patch.object(tracker.urllib.request, "urlopen", side_effect=error) as request:
            with patch.object(tracker.time, "sleep") as sleep:
                with self.assertRaises(urllib.error.HTTPError):
                    tracker.request_json("https://example.org")
        self.assertEqual(request.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [60, 60])


if __name__ == "__main__":
    unittest.main()
