#!/usr/bin/env python3
"""Offline tests for tools/refresh.py. No network: every outside call is replaced.

    python3 tools/test_refresh.py
"""
import datetime
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refresh  # noqa: E402

PROFILE_PAGE = """
<html><body>
<div id="gsc_prf_in">Xiaomin Zhong</div>
<table id="gsc_rsb_st"><tbody>
<tr><td class="gsc_rsb_sc1">Citations</td><td class="gsc_rsb_std">204</td><td class="gsc_rsb_std">203</td></tr>
<tr><td class="gsc_rsb_sc1">h-index</td><td class="gsc_rsb_std">8</td><td class="gsc_rsb_std">8</td></tr>
<tr><td class="gsc_rsb_sc1">i10-index</td><td class="gsc_rsb_std">8</td><td class="gsc_rsb_std">7</td></tr>
</tbody></table>
</body></html>
"""
URL = "https://scholar.google.com/citations?user=rSH7qsgAAAAJ"


class FakeResponse(io.BytesIO):
    def __init__(self, body, url):
        super().__init__(body.encode("utf-8"))
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def serving(body, url=URL + "&hl=en"):
    return mock.patch.object(refresh.urllib.request, "urlopen", return_value=FakeResponse(body, url))


class ScholarPage(unittest.TestCase):
    def test_reads_the_all_time_column(self):
        with serving(PROFILE_PAGE):
            got = refresh.fetch_scholar(URL, "Xiaomin Zhong")
        self.assertEqual(got, {"citations": 204, "h_index": 8, "i10_index": 8})

    def test_someone_elses_profile_is_refused(self):
        with serving(PROFILE_PAGE.replace("Xiaomin Zhong", "Another Person")):
            with self.assertRaises(refresh.Unavailable):
                refresh.fetch_scholar(URL, "Xiaomin Zhong")

    def test_human_check_page_is_not_worked_around(self):
        with serving("<html>Our systems have detected unusual traffic. captcha</html>"):
            with self.assertRaises(refresh.Unavailable) as ctx:
                refresh.fetch_scholar(URL, "Xiaomin Zhong")
        self.assertIn("human check", str(ctx.exception))

    def test_redirect_to_another_host_is_refused(self):
        with serving(PROFILE_PAGE, url="https://consent.google.com/m?continue=x"):
            with self.assertRaises(refresh.Unavailable):
                refresh.fetch_scholar(URL, "Xiaomin Zhong")

    def test_rate_limit_is_reported_not_raised_further(self):
        err = urllib.error.HTTPError(URL, 429, "Too Many Requests", {}, None)
        with mock.patch.object(refresh.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(refresh.Unavailable) as ctx:
                refresh.fetch_scholar(URL, "Xiaomin Zhong")
        self.assertIn("429", str(ctx.exception))


class Plausibility(unittest.TestCase):
    old = {"citations": 201, "h_index": 8, "i10_index": 8}

    def test_ordinary_growth_passes(self):
        self.assertIsNone(refresh.implausible({"citations": 204, "h_index": 8, "i10_index": 8}, self.old))
        self.assertIsNone(refresh.implausible({"citations": 199, "h_index": 8, "i10_index": 8}, self.old))

    def test_collapse_or_explosion_is_rejected(self):
        self.assertIsNotNone(refresh.implausible({"citations": 20, "h_index": 3, "i10_index": 1}, self.old))
        self.assertIsNotNone(refresh.implausible({"citations": 5000, "h_index": 8, "i10_index": 8}, self.old))
        self.assertIsNotNone(refresh.implausible({"citations": 204, "h_index": 14, "i10_index": 8}, self.old))

    def test_impossible_combinations_are_rejected(self):
        self.assertIsNotNone(refresh.implausible({"citations": 5, "h_index": 8, "i10_index": 0}, {"citations": 5, "h_index": 8, "i10_index": 0}))
        self.assertIsNotNone(refresh.implausible({"citations": 204, "h_index": 8, "i10_index": 30}, self.old))


class Sandbox(unittest.TestCase):
    """Points the module at a throwaway content folder."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        self.metrics, self.pubs, self.ignored = root / "metrics.json", root / "publications.json", root / "ignored_dois.json"
        self.patches = [
            mock.patch.object(refresh, "METRICS", self.metrics),
            mock.patch.object(refresh, "PUBS", self.pubs),
            mock.patch.object(refresh, "IGNORED", self.ignored),
            mock.patch.object(refresh, "today", return_value=datetime.date(2026, 11, 19)),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.dir.cleanup()

    def write_metrics(self, citations, date):
        self.metrics.write_text(json.dumps({
            "source": "Google Scholar", "source_url": URL,
            "citations": citations, "h_index": 8, "i10_index": 8, "date": date,
        }))

    def stored(self):
        return json.loads(self.metrics.read_text())


class MetricsDecision(Sandbox):
    new = {"citations": 204, "h_index": 8, "i10_index": 8}

    def test_changed_numbers_are_written_with_todays_date(self):
        self.write_metrics(201, "2026-11-18")
        with mock.patch.object(refresh, "fetch_scholar", return_value=self.new):
            result = refresh.refresh_metrics(dry_run=False)
        self.assertEqual(result["status"], "updated")
        self.assertEqual((self.stored()["citations"], self.stored()["date"]), (204, "2026-11-19"))
        self.assertIn("201 to 204", result["message"])

    def test_same_numbers_within_a_week_change_nothing(self):
        self.write_metrics(204, "2026-11-15")
        before = self.metrics.read_text()
        with mock.patch.object(refresh, "fetch_scholar", return_value=self.new):
            result = refresh.refresh_metrics(dry_run=False)
        self.assertEqual(result["status"], "unchanged")
        self.assertNotIn("message", result)
        self.assertEqual(self.metrics.read_text(), before)

    def test_same_numbers_after_a_week_are_confirmed(self):
        self.write_metrics(204, "2026-11-12")
        with mock.patch.object(refresh, "fetch_scholar", return_value=self.new):
            result = refresh.refresh_metrics(dry_run=False)
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(self.stored()["date"], "2026-11-19")

    def test_blocked_request_changes_nothing(self):
        self.write_metrics(201, "2026-10-01")
        before = self.metrics.read_text()
        with mock.patch.object(refresh, "fetch_scholar", side_effect=refresh.Unavailable("HTTP 429")):
            result = refresh.refresh_metrics(dry_run=False)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(self.metrics.read_text(), before)

    def test_implausible_numbers_change_nothing(self):
        self.write_metrics(201, "2026-10-01")
        before = self.metrics.read_text()
        with mock.patch.object(refresh, "fetch_scholar", return_value={"citations": 12, "h_index": 2, "i10_index": 0}):
            result = refresh.refresh_metrics(dry_run=False)
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(self.metrics.read_text(), before)

    def test_dry_run_writes_nothing(self):
        self.write_metrics(201, "2026-11-18")
        before = self.metrics.read_text()
        with mock.patch.object(refresh, "fetch_scholar", return_value=self.new):
            refresh.refresh_metrics(dry_run=True)
        self.assertEqual(self.metrics.read_text(), before)


class NewPapers(Sandbox):
    def setUp(self):
        super().setUp()
        self.pubs.write_text(json.dumps([
            {"doi": "10.1000/listed", "versions": ["10.1000/its-preprint"]},
        ]))
        self.ignored.write_text(json.dumps({"10.1000/dismissed": "not mine"}))

    def answers(self, url):
        if "europepmc" in url:
            return {"resultList": {"result": [
                {"doi": "10.1000/LISTED", "title": "Already on the site.", "pubYear": "2025"},
                {"doi": "10.1000/its-preprint", "title": "Earlier version", "pubYear": "2024"},
                {"doi": "10.1000/dismissed", "title": "Dismissed", "pubYear": "2024"},
                {"doi": "10.1000/notice", "title": "Correction: Already on the site", "pubYear": "2025"},
                {"doi": "10.1000/new-one", "title": "A new study of something.", "pubYear": "2026"},
            ]}}
        return {"group": [
            {"work-summary": [{"title": {"title": {"value": "A new study of something"}},
                               "publication-date": {"year": {"value": "2026"}}}],
             "external-ids": {"external-id": [{"external-id-type": "doi", "external-id-value": "10.1000/NEW-ONE"}]}},
            {"work-summary": [{"title": {"title": {"value": "Only on ORCID"}},
                               "publication-date": {"year": {"value": "2026"}}}],
             "external-ids": {"external-id": [{"external-id-type": "doi", "external-id-value": "10.1000/orcid-only"},
                                              {"external-id-type": "eid", "external-id-value": "2-s2.0-1"}]}},
        ]}

    def test_only_unlisted_papers_are_reported(self):
        with mock.patch.object(refresh.fetch_pub, "get_json", side_effect=self.answers):
            candidates, skipped, errors = refresh.new_papers()
        self.assertEqual(errors, [])
        self.assertEqual([c["doi"] for c in candidates], ["10.1000/new-one", "10.1000/orcid-only"])
        self.assertEqual(candidates[0]["where"], "Europe PMC and ORCID")
        self.assertEqual(candidates[0]["title"], "A new study of something")
        self.assertEqual([d for d, _ in skipped], ["10.1000/notice"])

    def test_a_failing_source_is_reported_and_the_other_still_used(self):
        def flaky(url):
            if "europepmc" in url:
                raise RuntimeError("timeout")
            return self.answers(url)
        with mock.patch.object(refresh.fetch_pub, "get_json", side_effect=flaky):
            candidates, _, errors = refresh.new_papers()
        self.assertEqual(len(errors), 1)
        self.assertIn("Europe PMC", errors[0])
        self.assertEqual([c["doi"] for c in candidates], ["10.1000/new-one", "10.1000/orcid-only"])

    def test_ignoring_a_doi_stops_it_being_reported(self):
        refresh.ignore("https://doi.org/10.1000/NEW-ONE", "preprint of a listed paper")
        with mock.patch.object(refresh.fetch_pub, "get_json", side_effect=self.answers):
            candidates, _, _ = refresh.new_papers()
        self.assertEqual([c["doi"] for c in candidates], ["10.1000/orcid-only"])
        self.assertEqual(json.loads(self.ignored.read_text())["10.1000/new-one"], "preprint of a listed paper")

    def test_issue_text_names_each_paper_and_both_actions(self):
        body = refresh.issue_body([{"doi": "10.1000/new-one", "title": "A | B", "year": "2026", "where": "ORCID"}])
        self.assertIn("https://doi.org/10.1000/new-one", body)
        self.assertIn("A / B", body)
        self.assertIn("add_doi", body)
        self.assertIn("ignore_doi", body)
        self.assertNotIn("—", body)
        self.assertNotIn("–", body)


if __name__ == "__main__":
    unittest.main(verbosity=1)
