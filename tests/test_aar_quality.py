"""Offline checks for AAR quality.

Run with:  python -m pytest tests/test_aar_quality.py -q
       or: python tests/test_aar_quality.py

These checks read the local exercise history (gitignored), so they run only
where that data exists.
"""

import glob
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import analyzer
import scenarios
import server

HISTORY_DIR = os.path.join(ROOT, "data", "history")


def load_history(name_contains):
    for path in sorted(glob.glob(os.path.join(HISTORY_DIR, "*.json"))):
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if name_contains.lower() in str(d.get("name", "")).lower():
            return d, path
    return None, None


def curated_for(d):
    title = ""
    for sl in (d.get("slides") or []):
        if str(sl.get("name", "")).strip() == "Title":
            title = str(((sl.get("data") or {}).get("scenario") or {}).get("title") or "").strip()
            break
    if not title:
        title = str(d.get("name", "")).replace("Table Top Exercise \u00b7 ", "").strip()
    return scenarios.curated_for_scenario(title)


class BCP2Quality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.path = load_history("extreme weather")
        if cls.d is None:
            raise unittest.SkipTest("BCP 2 history not available")

    def test_aar_generates(self):
        full, err = server.build_afteraction(
            self.d["name"], self.d["slides"], self.d.get("live_responses"),
            self.d.get("completed_date"), self.d.get("injects"), self.d.get("transcript"))
        self.assertIsNone(err)
        self.assertTrue(full)

    def test_readiness_and_capability(self):
        aa = [s for s in self.d["slides"]
              if str(s.get("name", "")).startswith("After Action Executive")][0]
        cap_rows = aa["data"].get("capability") or []
        talk = analyzer.analyze(
            self.d["transcript"], self.d.get("live_responses"), cap_rows,
            curated=curated_for(self.d))
        self.assertIsNotNone(talk)
        score = talk["score"]
        self.assertIn(score["rating"], ("Partially ready", "Ready", "Highly ready"))
        self.assertGreaterEqual(talk["capability"][0]["score"].split("/")[0].strip(), "3")
        # five capability domains
        self.assertEqual(len(talk["capability"]), 5)

    def test_written_response_linking(self):
        talk = analyzer.analyze(
            self.d["transcript"], self.d.get("live_responses"), None,
            curated=curated_for(self.d))
        r = talk["responses"]
        self.assertEqual(r["total"], 2)
        self.assertEqual(r["supported"], 2)
        self.assertEqual(r["missing"], 0)
        self.assertEqual(r["missing_titles"], [])

    def test_clean_question_summaries(self):
        q = analyzer.capture_question_responses(
            self.d["slides"], self.d["transcript"], self.d.get("live_responses"),
            curated=curated_for(self.d))
        self.assertEqual(len(q), 11)
        for row in q:
            self.assertTrue(row["captured"])
            self.assertNotIn("No response recorded.", row["summary"])
            # no placeholder joined with transcript phrase
            self.assertFalse("No response recorded." in row["summary"]
                            and ("Spoken:" in row["summary"] or "Summary:" in row["summary"]))
        # every summary has a clean fact or written content
        for row in q:
            self.assertTrue(row["summary"].strip())

    def test_derived_capa(self):
        aa = [s for s in self.d["slides"]
              if str(s.get("name", "")).startswith("After Action Executive")][0]
        cap_rows = aa["data"].get("capability") or []
        talk = analyzer.analyze(
            self.d["transcript"], self.d.get("live_responses"), cap_rows,
            curated=curated_for(self.d))
        capa = talk["capa"]
        self.assertEqual(len(capa), 7)
        for row in capa:
            self.assertIn("due", row)
            self.assertIn("target", row)
            self.assertTrue(str(row.get("due", "")).strip())
        # deadlines are stamped in server.build_afteraction from the exercise date
        full, err = server.build_afteraction(
            self.d["name"], self.d["slides"], self.d.get("live_responses"),
            self.d.get("completed_date"), self.d.get("injects"), self.d.get("transcript"))
        self.assertIsNone(err)
        self.assertIn("2027-01-27", full)
        self.assertIn("2027-02-26", full)
        self.assertIn("2027-03-28", full)


class NoTranscriptRuns(unittest.TestCase):
    def test_all_generate_aar(self):
        paths = sorted(glob.glob(os.path.join(HISTORY_DIR, "*.json")))
        if not paths:
            raise unittest.SkipTest("no history files")
        for path in paths:
            base = os.path.basename(path)
            if base.endswith(".reviewed.json"):
                continue
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            name = d.get("name")
            if not name:
                continue
            full, err = server.build_afteraction(
                name, d["slides"], d.get("live_responses"),
                d.get("completed_date"), d.get("injects"), d.get("transcript"))
            with self.subTest(path=base):
                self.assertIsNone(err, msg=str(err))
                self.assertTrue(full)




class AllScenarios(unittest.TestCase):
    """Every generated scenario deck builds an AAR without error."""

    @classmethod
    def setUpClass(cls):
        import scenarios as _scn
        # De-duplicate by title (SCENARIOS already extends BCP_SCENARIOS).
        seen = set()
        cls.scenarios = []
        for sc in (_scn.SCENARIOS or []):
            t = str(sc.get("title") or "").strip()
            if t in seen:
                continue
            seen.add(t)
            cls.scenarios.append(sc)
        cls.assertTrue(cls.scenarios, "no scenarios")

    def test_every_scenario_builds_aar(self):
        import scenarios as _scn
        import server
        for sc in self.scenarios:
            with self.subTest(title=sc.get("title")):
                deck = _scn._build_deck(sc)
                full, err = server.build_afteraction(
                    deck["name"], deck["slides"], None, "2026-01-01",
                    deck.get("injects"), [])
                self.assertIsNone(err, msg=str(err))
                self.assertTrue(full)

    def test_every_scenario_question_rows_match(self):
        import scenarios as _scn
        import analyzer
        for sc in self.scenarios:
            with self.subTest(title=sc.get("title")):
                deck = _scn._build_deck(sc)
                qs = analyzer.slide_questions(deck["slides"])
                rows = analyzer.capture_question_responses(
                    deck["slides"], [], None)
                self.assertEqual(len(rows), len(qs))

    def test_bcp_scenarios_have_curated_data(self):
        import scenarios as _scn
        for sc in self.scenarios:
            title = str(sc.get("title") or "").strip()
            if not title.startswith("BCP"):
                continue
            with self.subTest(title=title):
                cur = _scn.curated_for_scenario(title)
                self.assertIsNotNone(cur)

    def test_every_scenario_capa_items_rendered(self):
        import scenarios as _scn
        import server
        for sc in self.scenarios:
            actions = sc.get("actions") or []
            if not actions:
                continue
            with self.subTest(title=sc.get("title")):
                deck = _scn._build_deck(sc)
                full, err = server.build_afteraction(
                    deck["name"], deck["slides"], None, "2026-01-01",
                    deck.get("injects"), [])
                self.assertIsNone(err, msg=str(err))
                import html as _html
                for a in actions:
                    self.assertIn(_html.escape(str(a.get("item") or "")), full)


class SpeechCleanup(unittest.TestCase):
    """ASR fix sets clean speech for each scenario family."""

    def test_bcp_fixes_clean_speech(self):
        import bcp
        cases = {
            "church white": "Church & Dwight",
            "cx one": "CXOne",
            "nina site": "Neenah site",
        }
        for raw, expected in cases.items():
            out = analyzer._clean_speech(raw, asr_fixes=bcp.BCP_ASR_FIXES)
            self.assertIn(expected, out, msg="%s -> %s" % (raw, out))

    def test_it_fixes_clean_speech(self):
        import scenarios as _scn
        fixes = _scn.IT_ASR_FIXES
        cases = {
            "siem": "SIEM",
            "pam": "PAM",
            "mfa": "MFA",
            "vpn": "VPN",
        }
        for raw, expected in cases.items():
            out = analyzer._clean_speech(raw, asr_fixes=fixes)
            self.assertIn(expected, out, msg="%s -> %s" % (raw, out))

    def test_bo_fixes_clean_speech(self):
        import scenarios as _scn
        fixes = _scn.BO_ASR_FIXES
        cases = {
            "wfm": "WFM",
            "sla": "SLA",
            "ivr": "IVR",
            "acd": "ACD",
        }
        for raw, expected in cases.items():
            out = analyzer._clean_speech(raw, asr_fixes=fixes)
            self.assertIn(expected, out, msg="%s -> %s" % (raw, out))

    def test_curated_asr_fixes_resolve_for_it_and_bo(self):
        import scenarios as _scn
        for title in ("Cyber-Intrusion", "Vishing Attack"):
            cur = _scn.curated_for_scenario(title)
            self.assertIsNotNone(cur)
            self.assertTrue(cur.get("asr_fixes"))


class ScenarioHighlightFallback(unittest.TestCase):
    """Uncurated scenarios fall back to their own highlights and lessons."""

    def test_fallback_uses_scenario_highlights(self):
        import scenarios as _scn
        import analyzer
        sc = next(s for s in _scn.SCENARIOS
                  if str(s.get("title") or "").startswith("Cyber-Intrusion"))
        deck = _scn._build_deck(sc)
        aa = [sl for sl in deck["slides"]
              if str(sl.get("name", "")).startswith("After Action Executive")][0]
        cap_rows = aa["data"].get("capability") or []
        sh = list(aa["data"].get("highlights") or []) + list(aa["data"].get("lessons") or [])
        talk = analyzer.analyze(
            ["The team discussed the incident and response."], None, cap_rows,
            curated=None, scenario_highlights=sh)
        self.assertIsNotNone(talk)
        expected = [analyzer._trim_sentence(h, 220) for h in sh]
        self.assertEqual(talk["summary_bullets"], expected[:5])

    def test_no_fallback_without_highlights(self):
        import scenarios as _scn
        import analyzer
        sc = next(s for s in _scn.SCENARIOS
                  if str(s.get("title") or "").startswith("Cyber-Intrusion"))
        deck = _scn._build_deck(sc)
        aa = [sl for sl in deck["slides"]
              if str(sl.get("name", "")).startswith("After Action Executive")][0]
        cap_rows = aa["data"].get("capability") or []
        talk = analyzer.analyze(
            ["The team discussed the incident and response."], None, cap_rows,
            curated=None, scenario_highlights=None)
        self.assertIsNotNone(talk)
        sh = list(aa["data"].get("highlights") or [])
        trimmed = [analyzer._trim_sentence(h, 220) for h in sh]
        for b in talk["summary_bullets"]:
            self.assertNotIn(b, trimmed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
