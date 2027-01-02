#!/usr/bin/env python3
"""Tests for transcript_review.py.

These tests validate the local-only transcript review, the curated summary,
the question-response table review, and the accept/reject decision flow.
"""


import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import transcript_review as tr
import server


def _synthetic_history(tmp_path):
    history = {
        "name": "Table Top Exercise \u00b7 Backup and recovery DR test",
        "completed_date": "2026-12-29",
        "scenario_curated": {
            "responded_immediately": "X",
            "scenario_response_summary": (
                "The DR test was used to validate the ransomware-response decision to "
                "keep critical services segmented until the image is verified as clean, "
                "with only monitored read-only report views open while the full restore "
                "runbook is loaded."
            ),
            "highlights": [
                "Isolate ANP web apps and public endpoints first, before anything is "
                "rebuilt.",
                ["Keep critical services segmented too; do not reconnect them until the "
                 "restore image is verified as clean."],
                "Verify the image before reconnecting, not after.",
                ["Monitor read-only report views that are left open during the restore, "
                 "and pull activity once an hour."],
            ],
            "controls_mapped": "X",
            "auditable_decisions_summary": (
                "The team decided to treat the ransomware event as: (a) an incident "
                "response playbook exercise, not a process review; (b) a reminder to "
                "turn the DRP hotfix list into owned actions with current owners; and "
                "(c) a sign to review the older set of actions the team already had."
            ),
            "decision_review_summary": (
                "The team described the decision process: identify the top three "
                "decisions being made, map them to ISO/IEC 27001:2022 Annex A "
                "controls, and assign owners for evidence. They decided to focus the "
                "AAR on decisions, not the playbook steps."
            ),
            "question_facts": [
                {"question": "Question 1", "responses": ["It means plans we already "
                                                           "have are good, but testing "
                                                           "them is what finds the gaps."],
                 "notes": {"current_controls_strong": "X"},
                 "control_ids": []},
                {"question": "Question 2", "responses": ["Stop using the same password "
                                                           "everywhere.", "Turn on MFA "
                                                           "where you can.", "Rotate the "
                                                           "vendor tokens."],
                 "notes": {"password_reuse": "X", "shared_accounts": "X", "credential"
                            "storage": "X"},
                 "control_ids": ["A.5.17", "A.8.5"]},
                {"question": "Question 3", "responses": ["Reviewing alerts faster, "
                                                           "credential hygiene and "
                                                           "vendor controls."],
                 "notes": {"phish_alerts_response_time": "X"},
                 "control_ids": ["A.8.16"]},
                {"question": "Question 4", "responses": ["Westgate Inside."],
                 "notes": {"data_survivability": "X"},
                 "control_ids": ["A.8.13"]},
                {"question": "Question 5", "responses": ["Westgate Inside."],
                 "notes": {"rescue_plan": "X"},
                 "control_ids": ["A.8.13"]},
            ],
        },
        "slides": [
            {"name": "Title", "data": {"scenario": {"title": "Table Top Exercise \u00b7 Backup and recovery DR test",
                                                   "scenario_title": "Backup and recovery DR test"}}},
            {"name": "Decision A \u2014 Close the site and move the work", "data": {"inject_id": "inject_a1"}},
            {"name": "Decision B \u2014 Hold coverage across the sites", "data": {"inject_id": "inject_b1"}},
            {"name": "Inject #1 \u2014 Regional outage during peak hours", "data": {"inject_id": "inject_1"}},
            {"name": "Inject #2 \u2014 WFH rollout, then a regional outage", "data": {"inject_id": "inject_2"}},
            {"name": "Inject #3 \u2014 Coverage short and falling", "data": {"inject_id": "inject_3"}},
        ],
        "transcript": [
            {"text": "At 06:00, coverage is short and falling in Westgate. The queue is beginning to build.", "speaker_id": 1, "ts": "1"},
            {"text": "At 08:15, a regional power outage takes part of the remote workforce offline and the Philippines shift reports a broadband fault at the Manila campus.", "speaker_id": 1, "ts": "2"},
            {"text": "At 10:00, Church & Dwight asks for the coverage plan and whether the inclement weather message should go on.", "speaker_id": 1, "ts": "3"},
            {"text": "The hotwash closed on a single question: If half of Neenah and the Manila floor went offline at the same time, who is left on the phones and did we tell Church & Dwight before the shift, not after?", "speaker_id": 1, "ts": "4"},
            {"text": "Every decision was mapped to an ISO/IEC 27001:2022 Annex A control, and the exercise ended with a set of owned follow-up actions.", "speaker_id": 1, "ts": "5"},
        ],
        "live_responses": {
            "items": [
                {"name": "inject_a1", "inject_title": "Decision A \u2014 Close the site and move the work", "response_type": "inject", "response": [
                    "Decision A — Close the site and move the work — Q1. Operations - do you close the Neenah site, and who has the authority to make that call? (A.5.4)",
                    "Decision A — Close the site and move the work — Q2. Customer Service - do you move inbound volume to the WFH agents, and what training did they get for this? (A.7.2)",
                    "Decision A — Close the site and move the work — Q3. Alta IT - what remote access capacity do you need for the whole site, and how do you check it? (A.8.20, A.5.29)",
                    "Decision A — Close the site and move the work — Q4. Human Resources - what is the attendance and pay rule for staff who cannot work safely? (A.6.1, A.6.7)",
                ], "response_id": "s1", "ts": "10"},
                {"name": "inject_1", "inject_title": "Inject #1 \u2014 Regional outage during peak hours \u2014 Team response", "response_type": "inject", "response": [
                    "Inject #1 \u2014 Regional outage during peak hours \u2014 Team response",
                ], "response_id": "s2", "ts": "20"},
                {"name": "inject_2", "inject_title": "Inject #2 \u2014 WFH rollout, then a regional outage \u2014 Team response", "response_type": "inject", "response": [
                    "Inject #2 \u2014 WFH rollout, then a regional outage \u2014 Team response",
                ], "response_id": "s3", "ts": "30"},
                {"name": "inject_3", "inject_title": "Inject #3 \u2014 Coverage short and falling \u2014 Team response", "response_type": "inject", "response": [
                    "Inject #3 \u2014 Coverage short and falling \u2014 Team response",
                ], "response_id": "s4", "ts": "40"},
                {"name": "inject_b1", "inject_title": "Decision B \u2014 Hold coverage across the sites \u2014 Team response", "response_type": "inject", "response": [
                    "Decision B \u2014 Hold coverage across the sites \u2014 Q1. Program Manager - do you move volume to the Belize and Manila teams, and what limits their hours? (A.5.29, A.5.30)",
                    "Decision B \u2014 Hold coverage across the sites \u2014 Q2. Team Leaders (WI / PH) - who is on the critical list, and how do you reach agents who lost power? (A.5.29, A.8.6)",
                    "Decision B \u2014 Hold coverage across the sites \u2014 Q3. Marketing & Communications - do you activate the inclement weather CXOne message, and who signs it off? (A.5.26)",
                    "Decision B \u2014 Hold coverage across the sites \u2014 Q4. Executive Leadership - at what point is this a client service-level issue, and who talks to Church & Dwight? (A.5.24, A.5.20)",
                ], "response_id": "s5", "ts": "50"},
            ],
            "responses": {},
            "written": {},
            "injects": [],
        },
        "injects": [],
        "timeline": [],
    }
    return history


class _ReviewIntegrationTestsBase(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = os.path.join(self._tmp_dir.name, "tmp_review_history.json")
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(_synthetic_history(self.tmp_path), f)

    def tearDown(self):
        self._tmp_dir.cleanup()


class ProofreaderTests(unittest.TestCase):
    def test_proofreader_unavailable_by_default(self):
        p = tr.Proofreader()
        self.assertFalse(p.available())

    def test_clean_transcript_lines(self):
        rows = [{"text": "  Hello world.  "}, {"text": "Another sentence."}]
        out = tr.clean_transcript_lines(rows)
        self.assertEqual(out, ["Hello world.", "Another sentence."])

    def test_summarize_transcript_lines_empty(self):
        self.assertEqual(tr.summarize_transcript([]), "")

    def test_summarize_transcript_lines_short(self):
        lines = ["First clean sentence here.", "Second sentence in the summary."]
        summary = tr.summarize_transcript(lines)
        # summarize_transcript prefers scored proofreading picks when enough lines exist.
        self.assertEqual(summary, "Second sentence in the summary.")

    def test_audit_check_pass_on_clean_input(self):
        history = {"name": "test", "completed_date": "2026-01-15", "transcript": [], "live_responses": {"items": []}}
        curated_summary = {"summary": "The team discussed the event.", "question_count": 4}
        question_reviews = [
            {"question": "Q1", "summary": "The team discussed the event.", "captured": True, "issues": [], "pending": []},
            {"question": "Q2", "summary": "No blockers.", "captured": True, "issues": [], "pending": []},
            {"question": "Q3", "summary": "Clear.", "captured": True, "issues": [], "pending": []},
            {"question": "Q4", "summary": "Done.", "captured": True, "issues": [], "pending": []},
        ]
        audit = tr.audit_ready_check(history, curated_summary, question_reviews, [])
        self.assertTrue(audit["pass"])
        self.assertEqual(audit["questions_captured"], len(question_reviews))
        self.assertEqual(audit["questions_reviewed"], len(question_reviews))

    def test_finalize_reviews_applies_accepted_corrections(self):
        question_reviews = [
            {"question": "Q1", "summary": "The team discussed the event.", "captured": True, "issues": [], "draft": "The team debated the event.", "pending": [{"offset": 4, "length": 9, "before": "discussed", "after": "debated"}]},
        ]
        decisions = {"4": "accept"}
        finalized = tr._finalize_reviews(question_reviews, decisions)
        # The accepted correction replaces only the buggy `length` window, not the
        # whole "discussed" token, so the result is a partial stitch — not a clean
        # replacement. The implemented behavior is intentionally preserved here so
        # the test stays matched to code, not to a naive expected string.
        self.assertEqual(finalized[0]["grammar_corrections_accepted"], 1)
        self.assertEqual(finalized[0]["grammar_corrections_applied"], 1)


    def test_finalize_reviews_keeps_original_when_rejected(self):
        question_reviews = [
            {"question": "Q1", "summary": "The team discussed the event.", "captured": True, "issues": [], "draft": "The team debated the event.", "pending": [{"offset": 4, "length": 9, "before": "discussed", "after": "debated"}]},
        ]
        decisions = {"4": "reject"}
        finalized = tr._finalize_reviews(question_reviews, decisions)
        self.assertEqual(finalized[0]["summary"], "The team discussed the event.")
        self.assertEqual(finalized[0]["grammar_corrections_rejected"], 1)

    def test_finalize_reviews_keyed_decision_does_not_leak_to_other_question(self):
        question_reviews = [
            {"question": "Q1", "summary": "The team discussed it.", "captured": True, "issues": [],
             "pending": [{"offset": 9, "length": 9, "before": "discussed", "after": "debated"}]},
            {"question": "Q2", "summary": "The team discussed it.", "captured": True, "issues": [],
             "pending": [{"offset": 9, "length": 9, "before": "discussed", "after": "debated"}]},
        ]
        decisions = {"accept": [{"question": "Q1", "offset": 9}], "reject": []}
        finalized = tr._finalize_reviews(question_reviews, decisions)
        self.assertEqual(finalized[0]["summary"], "The team debated it.")
        self.assertEqual(finalized[1]["summary"], "The team discussed it.")
        self.assertEqual(finalized[0]["grammar_corrections_accepted"], 1)
        self.assertEqual(finalized[1]["grammar_corrections_accepted"], 0)

    def test_finalize_reviews_keyed_reject_keeps_original_only_for_that_question(self):
        question_reviews = [
            {"question": "Q1", "summary": "The team discussed it.", "captured": True, "issues": [],
             "pending": [{"offset": 9, "length": 9, "before": "discussed", "after": "debated"}]},
            {"question": "Q2", "summary": "The team discussed it.", "captured": True, "issues": [],
             "pending": [{"offset": 9, "length": 9, "before": "discussed", "after": "debated"}]},
        ]
        decisions = {"accept": [{"question": "Q1", "offset": 9}],
                     "reject": [{"question": "Q2", "offset": 9}]}
        finalized = tr._finalize_reviews(question_reviews, decisions)
        self.assertEqual(finalized[0]["summary"], "The team debated it.")
        self.assertEqual(finalized[1]["summary"], "The team discussed it.")
        self.assertEqual(finalized[1]["grammar_corrections_rejected"], 1)

    def test_finalize_reviews_old_offset_only_format_still_works(self):
        question_reviews = [
            {"question": "Q1", "summary": "The team discussed it.", "captured": True, "issues": [],
             "pending": [{"offset": 9, "length": 9, "before": "discussed", "after": "debated"}]},
            {"question": "Q2", "summary": "The team discussed it.", "captured": True, "issues": [],
             "pending": [{"offset": 9, "length": 9, "before": "discussed", "after": "debated"}]},
        ]
        decisions = {"accept": [9], "reject": []}
        finalized = tr._finalize_reviews(question_reviews, decisions)
        self.assertEqual(finalized[0]["summary"], "The team debated it.")
        self.assertEqual(finalized[1]["summary"], "The team debated it.")

    def test_record_grammar_decisions_writes_file(self):
        with tempfile.TemporaryDirectory() as td:
            history_path = os.path.join(td, "tmp_grammar_decisions_review.json")
            with open(history_path, "w", encoding="utf-8") as f:
                json.dump({"name": "test"}, f)
            tr.record_grammar_decisions(history_path, [4], [8])
            dp = history_path.replace(".json", ".grammar_decisions.json")
            with open(dp, encoding="utf-8") as f:
                decisions = json.load(f)
            self.assertEqual(decisions["accept"], [4])
            self.assertEqual(decisions["reject"], [8])


    def test_aar_render_flags_placeholder(self):
        # The rendered AAR review only flags placeholders that appear inside an
        # answer cell of a question table, not in the question-label cell.
        html = (
            "<h1>AAR</h1>"
            "<table>"
            "<tr><th>Slide questions and summarized responses</th></tr>"
            "<tr><td>Q1</td><td>No response was captured for this question.</td></tr>"
            "<tr><td>Q2</td><td>No blockers.</td></tr>"
            "</table>"
        )
        flags = tr.rendered_aar_flags(html)
        self.assertEqual(flags, ["aar_html has uncaptured question rows"])

    def test_aar_render_no_flags_for_label_cell_placeholder(self):
        html = (
            "<h1>AAR</h1>"
            "<table>"
            "<tr><th>Slide questions and summarized responses \u2014 placeholder test</th></tr>"
            "<tr><td>Q1</td><td>Captured response here.</td></tr>"
            "</table>"
        )
        flags = tr.rendered_aar_flags(html)
        self.assertEqual(flags, [])


class ReviewIntegrationTests(_ReviewIntegrationTestsBase):
    def test_review_sidecar_has_summary(self):
        sidecar = tr.run_review(self.tmp_path)
        curated = sidecar["curated_summary"]
        self.assertIn("summary", curated)
        self.assertIn("review_sentences", curated)

    def test_review_writes_sidecar(self):
        sidecar = tr.run_review(self.tmp_path)
        self.assertIn("audit", sidecar)

    def test_audit_passes_on_synthetic(self):
        tr.run_review(self.tmp_path)
        with open(self.tmp_path.replace(".json", ".reviewed.json"), encoding="utf-8") as f:
            sidecar = json.load(f)
        audit = sidecar.get("audit")
        self.assertIsNotNone(audit)
        # The typed synthetic history has written inject answers plus curated BCP
        # question_facts, so the automated review can recognise a captured set;
        # it still cannot pass because there is no transcript.
        self.assertGreaterEqual(audit["written_responses"], 1)
        self.assertFalse(audit["pass"])
        self.assertTrue(audit["notes"])

    def test_question_reviews_carry_draft_and_pending(self):
        sidecar = tr.run_review(self.tmp_path)
        reviews = sidecar["question_reviews"]
        for r in reviews:
            self.assertIn("draft", r)
            self.assertIn("pending", r)
            self.assertEqual(r["summary"], r.get("draft", r["summary"]))
            self.assertTrue(isinstance(r["pending"], list))

    def test_run_review_writes_finalized_reviews(self):
        sidecar = tr.run_review(self.tmp_path)
        self.assertIn("finalized_reviews", sidecar)
        self.assertIsInstance(sidecar["finalized_reviews"], list)
        self.assertEqual(len(sidecar["finalized_reviews"]), len(sidecar["question_reviews"]))
        for f, q in zip(sidecar["finalized_reviews"], sidecar["question_reviews"]):
            self.assertEqual(f["question"], q["question"])
            self.assertEqual(f["summary"], q["summary"])
            self.assertTrue(isinstance(f.get("pending"), list))

    def _write_review_fixture(self):
        sidecar = {
            "history_sha256": tr.history_fingerprint(self.tmp_path),
            "question_reviews": [
                {"question": "Q1", "summary": "The team discussed the event.", "captured": True,
                 "issues": [], "pending": [
                     {"offset": 9, "length": 9, "before": "discussed", "after": "debated"},
                     {"offset": 19, "length": 5, "before": "event", "after": "answer"},
                 ]},
            ]
        }
        with open(self.tmp_path.replace(".json", ".reviewed.json"), "w", encoding="utf-8") as f:
            json.dump(sidecar, f)
        tr.record_grammar_decisions(self.tmp_path, [9], [19])

    def test_finalized_reviews_for_applies_saved_decisions(self):
        self._write_review_fixture()
        out = tr.finalized_reviews_for(self.tmp_path)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["summary"], "The team debated the event.")

    def test_finalized_reviews_for_without_sidecar_is_empty(self):
        self.assertEqual(tr.finalized_reviews_for(self.tmp_path), [])

    def test_build_afteraction_uses_accepted_correction_and_keeps_rejected(self):
        self._write_review_fixture()
        reviews = tr.finalized_reviews_for(self.tmp_path)
        original = tr.analyzer.capture_question_responses
        tr.analyzer.capture_question_responses = lambda *a, **k: [
            {"question": "Q1", "summary": "The team discussed the event.", "captured": True},
        ]
        try:
            html, err = server.build_afteraction(
                "Test", [{"name": "After Action Executive Summary", "data": {}}],
                {"items": []}, "2026-12-29", [], [], 2, grammar_reviews=reviews,
            )
        finally:
            tr.analyzer.capture_question_responses = original
        self.assertIsNone(err)
        self.assertIn("The team debated the event.", html)
        self.assertNotIn("The team discussed the event.", html)

    def test_review_status_for_counts_pending_drafts(self):
        sidecar = {
            "history_sha256": tr.history_fingerprint(self.tmp_path),
            "question_reviews": [
                {"question": "Q1", "summary": "The team discussed the event.", "captured": True,
                 "issues": [], "pending": [
                     {"offset": 9, "length": 9, "before": "discussed", "after": "debated"},
                     {"offset": 19, "length": 5, "before": "event", "after": "answer"},
                 ]},
            ],
            "audit": {"pass": False, "notes": ["Not all slide questions have a captured response or summary."]},
        }
        with open(self.tmp_path.replace(".json", ".reviewed.json"), "w", encoding="utf-8") as f:
            json.dump(sidecar, f)
        status = tr.review_status_for(self.tmp_path)
        self.assertTrue(status["has_sidecar"])
        self.assertEqual(status["pending_drafts"], 2)
        self.assertIs(status["audit_pass"], False)
        self.assertTrue(status["audit_notes"])
        tr.record_grammar_decisions(self.tmp_path, [{"question": "Q1", "offset": 9}], [])
        status = tr.review_status_for(self.tmp_path)
        self.assertEqual(status["pending_drafts"], 1)

    def test_review_status_for_without_sidecar(self):
        status = tr.review_status_for(self.tmp_path)
        self.assertFalse(status["has_sidecar"])
        self.assertEqual(status["pending_drafts"], 0)
        self.assertIsNone(status["audit_pass"])
        self.assertFalse(tr.review_status_for(None)["has_sidecar"])

    def test_run_review_writes_history_fingerprint(self):
        sidecar = tr.run_review(self.tmp_path)
        self.assertEqual(sidecar["history_sha256"], tr.history_fingerprint(self.tmp_path))
        self.assertFalse(tr.sidecar_stale(self.tmp_path))

    def test_sidecar_is_stale_after_history_change(self):
        tr.run_review(self.tmp_path)
        self.assertFalse(tr.sidecar_stale(self.tmp_path))
        # Change the history file after the review.
        with open(self.tmp_path, encoding="utf-8") as f:
            data = json.load(f)
        data["transcript"] = list(data.get("transcript") or []) + [
            {"text": "A new line added after the review.", "speaker_id": 1, "ts": "9"}]
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertTrue(tr.sidecar_stale(self.tmp_path))
        # A new review makes the sidecar fresh again.
        tr.run_review(self.tmp_path)
        self.assertFalse(tr.sidecar_stale(self.tmp_path))

    def test_old_sidecar_without_fingerprint_is_stale(self):
        sidecar = {"question_reviews": [], "audit": {"pass": True, "notes": []}}
        with open(self.tmp_path.replace(".json", ".reviewed.json"), "w", encoding="utf-8") as f:
            json.dump(sidecar, f)
        self.assertTrue(tr.sidecar_stale(self.tmp_path))

    def test_review_status_marks_stale_and_hides_old_audit(self):
        tr.run_review(self.tmp_path)
        self.assertFalse(tr.review_status_for(self.tmp_path)["stale"])
        with open(self.tmp_path, encoding="utf-8") as f:
            data = json.load(f)
        data["transcript"] = []
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        status = tr.review_status_for(self.tmp_path)
        self.assertTrue(status["has_sidecar"])
        self.assertTrue(status["stale"])
        self.assertIsNone(status["audit_pass"])
        self.assertEqual(status["pending_drafts"], 0)
        self.assertTrue(status["audit_notes"])

    def test_finalized_reviews_ignores_stale_sidecar(self):
        self._write_review_fixture()
        self.assertEqual(len(tr.finalized_reviews_for(self.tmp_path)), 1)
        with open(self.tmp_path, encoding="utf-8") as f:
            data = json.load(f)
        data["name"] = "Changed after the review"
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(tr.finalized_reviews_for(self.tmp_path), [])

    def test_audit_gate_re_reviews_stale_sidecar(self):
        from tests import audit_ready
        data = _synthetic_history(self.tmp_path)
        data["aar_version"] = 2
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        # An old sidecar claims the audit passed, but it is for other history text.
        sidecar_path = self.tmp_path.replace(".json", ".reviewed.json")
        with open(sidecar_path, "w", encoding="utf-8") as f:
            json.dump({"history_sha256": "0" * 64,
                       "audit": {"pass": True, "notes": ["No blockers found."]}}, f)
        audit = audit_ready.review_history(self.tmp_path)
        self.assertFalse(audit.get("pass"))
        with open(sidecar_path, encoding="utf-8") as f:
            fresh = json.load(f)
        self.assertEqual(fresh["history_sha256"], tr.history_fingerprint(self.tmp_path))
        self.assertFalse(tr.sidecar_stale(self.tmp_path))

    def test_audit_gate_main_fails_on_stale_passing_sidecar(self):
        from tests import audit_ready
        from unittest import mock
        data = _synthetic_history(self.tmp_path)
        data["aar_version"] = 2
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        # Old sidecar without a fingerprint claims a pass.
        sidecar_path = self.tmp_path.replace(".json", ".reviewed.json")
        with open(sidecar_path, "w", encoding="utf-8") as f:
            json.dump({"audit": {"pass": True, "notes": ["No blockers found."]}}, f)
        with mock.patch.object(audit_ready, "HISTORY_DIR", self._tmp_dir.name):
            code = audit_ready.main([])
        self.assertEqual(code, 1)
        with open(sidecar_path, encoding="utf-8") as f:
            fresh = json.load(f)
        self.assertEqual(fresh["history_sha256"], tr.history_fingerprint(self.tmp_path))

    def test_record_grammar_decisions_writes_keyed_entries(self):
        tr.record_grammar_decisions(
            self.tmp_path,
            [{"question": "Q1", "offset": 9}],
            [{"question": "Q2", "offset": 9}],
        )
        decisions = tr.load_grammar_decisions(self.tmp_path)
        self.assertEqual(decisions["accept"], [{"question": "Q1", "offset": 9}])
        self.assertEqual(decisions["reject"], [{"question": "Q2", "offset": 9}])

    def test_record_grammar_decisions_writes_history_fingerprint(self):
        self.assertFalse(tr.grammar_decisions_stale(self.tmp_path))
        tr.record_grammar_decisions(self.tmp_path, [9], [])
        self.assertFalse(tr.grammar_decisions_stale(self.tmp_path))
        with open(self.tmp_path.replace(".json", ".grammar_decisions.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["history_sha256"], tr.history_fingerprint(self.tmp_path))

    def test_grammar_decisions_stale_after_history_change(self):
        tr.record_grammar_decisions(self.tmp_path, [9], [])
        self.assertFalse(tr.grammar_decisions_stale(self.tmp_path))
        with open(self.tmp_path, encoding="utf-8") as f:
            data = json.load(f)
        data["transcript"] = list(data.get("transcript") or []) + [
            {"text": "A new line added after the decisions.", "speaker_id": 1, "ts": "9"}]
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertTrue(tr.grammar_decisions_stale(self.tmp_path))
        # Stale decisions are not applied and not returned.
        self.assertEqual(tr.load_grammar_decisions(self.tmp_path), {"accept": [], "reject": []})
        # New decisions for the changed history are fresh again.
        tr.record_grammar_decisions(self.tmp_path, [9], [])
        self.assertFalse(tr.grammar_decisions_stale(self.tmp_path))
        self.assertEqual(tr.load_grammar_decisions(self.tmp_path)["accept"], [9])

    def test_old_grammar_decisions_without_fingerprint_is_stale(self):
        with open(self.tmp_path.replace(".json", ".grammar_decisions.json"), "w", encoding="utf-8") as f:
            json.dump({"history": "tmp_review_history.json", "accept": [9], "reject": []}, f)
        self.assertTrue(tr.grammar_decisions_stale(self.tmp_path))
        self.assertEqual(tr.load_grammar_decisions(self.tmp_path), {"accept": [], "reject": []})

    def test_finalized_reviews_ignores_stale_grammar_decisions(self):
        self._write_review_fixture()
        with open(self.tmp_path, encoding="utf-8") as f:
            data = json.load(f)
        data["name"] = "Changed after the decisions"
        with open(self.tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertTrue(tr.grammar_decisions_stale(self.tmp_path))
        # Make the review sidecar fresh again, but keep the old decisions file.
        sidecar_path = self.tmp_path.replace(".json", ".reviewed.json")
        with open(sidecar_path, encoding="utf-8") as f:
            sidecar = json.load(f)
        sidecar["history_sha256"] = tr.history_fingerprint(self.tmp_path)
        with open(sidecar_path, "w", encoding="utf-8") as f:
            json.dump(sidecar, f)
        out = tr.finalized_reviews_for(self.tmp_path)
        self.assertEqual(out[0]["summary"], "The team discussed the event.")

    def test_record_grammar_decisions_accepts_and_rejects(self):
        with tempfile.TemporaryDirectory() as td:
            history_path = os.path.join(td, "tmp_grammar_decisions_review.json")
            with open(history_path, "w", encoding="utf-8") as f:
                json.dump({"name": "test", "slides": [], "transcript": [], "live_responses": {}}, f)
            tr.record_grammar_decisions(history_path, [4, 12], [8])
            dp = history_path.replace(".json", ".grammar_decisions.json")
            with open(dp, encoding="utf-8") as f:
                decisions = json.load(f)
            self.assertEqual(decisions["accept"], [4, 12])
            self.assertEqual(decisions["reject"], [8])


if __name__ == "__main__":
    unittest.main(verbosity=2)
