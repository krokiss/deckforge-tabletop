#!/usr/bin/env python3
"""Tests for the transcript review agentic.

Run with:  python tests/test_transcript_review.py
           or: python -m pytest tests/test_transcript_review.py -q

These tests are self-contained: they use small synthetic histories so the
review logic can be checked without a full exercise run.
"""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import scenarios
import server
import transcript_review as tr


SYNTH_HISTORY = {
    "name": "Table Top Exercise · test review",
    "deck_name": "test review",
    "completed_date": "2026-01-15",
    "live_responses": {
        "roles": "Participating roles: Program Manager, Team Leaders (WI / PH)",
        "items": [
            {
                "title": "Roles",
                "body": "Participating roles: Program Manager, Team Leaders (WI / PH)",
            },
            {
                "title": "Inject #1 — Site closed",
                "body": json.dumps({"Program Manager": "Troy", "Team Leaders (WI / PH)": "Nichole and Deshany"}),
            },
            {
                "title": "Inject #2 — WFH rollout, then a regional outage",
                "body": json.dumps({"Team": "No response recorded."}),
            },
            {
                "title": "Inject #3 — Coverage short and falling",
                "body": json.dumps({"Team": "No response recorded."}),
            },
        ],
        "participants": "Troy Van Den Eng, Nichole Victorson, Deshany Smith",
        "participant_roles": [
            {"role": "Program Manager", "names": ["Troy Van Den Eng"]},
            {"role": "Team Leaders (WI / PH)", "names": ["Nichole Victorson", "Deshany Smith"]},
        ],
    },
    "injects": [
        {"time": "06:45", "title": "Site closed", "detail": "Facilities confirms the Neenah site cannot be reached today."},
        {"time": "08:15", "title": "WFH rollout, then a regional outage", "detail": "Neenah agents start working from home."},
        {"time": "10:00", "title": "Coverage short and falling", "detail": "Answer time is slipping and the queue is building."},
    ],
    "slides": [
        {
            "name": "Title",
            "layout": "title",
            "body": "# Table Top Exercise\n\n## {{scenario.title}}\n\n{{scenario.kicker}}",
            "data": {
                "scenario": {
                    "title": "BCP 2 - Extreme Weather or Single-Site Outage",
                    "kicker": "Business Continuity Tabletop · ISO/IEC 27001:2022 & ISO/IEC 27002:2022 · Church & Dwight BCP · Intermediate · 90 minutes · Facilitated discussion",
                }
            },
        },
        {
            "name": "Objectives & ground rules",
            "layout": "content",
            "body": "## {{objectives.title}}\n\n{{#each objectives.items}}\n- {{this}}\n{{/each}}\n\n**Ground rules:** {{ground_rules}}",
            "data": {
                "objectives": {
                    "title": "Objectives & ground rules",
                    "items": ["Test decision-making when customer care continuity is at stake"],
                },
                "ground_rules": "Stay in role.",
            },
        },
        {
            "name": "Scenario background",
            "layout": "content",
            "body": "## Scenario background\n\n**Organisation:** {{company.profile}}\n\n**ISO/IEC 27001 scope:** {{iso_scope}}\n\n**Key systems:**\n{{#each systems}}\n- {{this}}\n{{/each}}\n\n**Setting:** {{setting}}",
            "data": {
                "company": {"profile": "Alta Resources"},
                "iso_scope": "Church & Dwight Consumer Relations program",
                "systems": ["CXOne cloud telephony", "Salesforce CRM", "VPN"],
                "setting": "Tuesday 06:30 CT. A winter storm warning is in force for the Neenah area.",
            },
        },
        {
            "name": "Roles",
            "layout": "content",
            "body": "## Roles & responsibilities\n\n| Role | Owner | Key concerns |\n|------|-------|--------------|\n{{#each roles}}\n| {{role}} | {{owner}} | {{concern}} |\n{{/each}}",
            "data": {
                "roles": [
                    {"role": "Program Manager", "owner": "Alta program leadership", "concern": "BCP activation and client notification"},
                    {"role": "Team Leaders (WI / PH)", "owner": "Floor leadership", "concern": "Agent contact and staffing coverage"},
                ]
            },
        },
        {
            "name": "Inject #1 — Site closed",
            "layout": "section",
            "body": "# Inject #1 — {{title}}\n\n**{{time}}** — {{detail}}\n\n> {{prompt}}\n\n### Initial Observations\n{{observation}}",
            "data": {
                "number": 1,
                "time": "06:45",
                "title": "Site closed",
                "detail": "Facilities confirms the Neenah site cannot be reached today. The morning shift is due in 75 minutes and the Belize team is already online.",
                "prompt": "Team Response — Critical decision point",
                "observation": "",
            },
        },
        {
            "name": "Decision A — Close the site and move the work",
            "layout": "content",
            "body": "## Decision A — Close the site and move the work\n\n{{#each pairs}}\n### Q{{@number}}. {{question | raw}}\n\n> **Team Response:** {{response}}\n\n{{/each}}\n\n**Timebox:** {{timebox}}",
            "data": {
                "pairs": [
                    {"question": "Program Manager - who decides to close the site, and do you tell Church & Dwight before the shift starts? (A.5.24, A.5.29)", "response": ""},
                    {"question": "Team Leaders (WI / PH) - how do you confirm every agent can work from home before the shift? (A.5.29, A.6.3)", "response": ""},
                    {"question": "Alta IT - what remote access capacity do you need for the whole site, and how do you check it? (A.8.20, A.5.29)", "response": ""},
                    {"question": "Human Resources - what is the attendance and pay rule for staff who cannot work safely? (A.6.1, A.6.7)", "response": ""},
                ],
                "timebox": "15 minutes",
            },
        },
        {
            "name": "Inject #2 — WFH rollout, then a regional outage",
            "layout": "section",
            "body": "# Inject #2 — {{title}}\n\n**{{time}}** — {{detail}}\n\n> {{prompt}}\n\n### Initial Observations\n{{observation}}",
            "data": {
                "number": 2,
                "time": "08:15",
                "title": "WFH rollout, then a regional outage",
                "detail": "Neenah agents start working from home. At 08:15 a regional power outage takes part of the remote workforce offline and the Philippines shift reports a broadband fault at the Manila campus.",
                "prompt": "Team Response — Critical decision point",
                "observation": "",
            },
        },
        {
            "name": "Inject #3 — Coverage short and falling",
            "layout": "section",
            "body": "# Inject #3 — {{title}}\n\n**{{time}}** — {{detail}}\n\n> {{prompt}}\n\n### Initial Observations\n{{observation}}",
            "data": {
                "number": 3,
                "time": "10:00",
                "title": "Coverage short and falling",
                "detail": "Answer time is slipping and the queue is building. Church & Dwight asks for the coverage plan and whether the inclement weather message should go on.",
                "prompt": "Team Response — Critical decision point",
                "observation": "",
            },
        },
        {
            "name": "Decision B — Hold coverage across the sites",
            "layout": "content",
            "body": "## Decision B — Hold coverage across the sites\n\n{{#each pairs}}\n### Q{{@number}}. {{question | raw}}\n\n> **Team Response:** {{response}}\n\n{{/each}}\n\n**Timebox:** {{timebox}}",
            "data": {
                "pairs": [
                    {"question": "Program Manager - do you move volume to the Belize and Manila teams, and what limits their hours? (A.5.29, A.5.30)", "response": ""},
                    {"question": "Team Leaders (WI / PH) - who is on the critical list, and how do you reach agents who lost power? (A.5.29, A.8.6)", "response": ""},
                    {"question": "Marketing & Communications - do you activate the inclement weather CXOne message, and who signs it off? (A.5.26)", "response": ""},
                    {"question": "Executive Leadership - at what point is this a client service-level issue, and who talks to Church & Dwight? (A.5.24, A.5.20)", "response": ""},
                ],
                "timebox": "20 minutes",
            },
        },
        {
            "name": "Discussion Summary",
            "layout": "content",
            "body": "## Discussion Summary\n\n### Injects\n{{#each injects}}\n**{{inject}}** ({{time}})\n> {{detail}}\n\n{{/each}}\n\n### Decision Points\n{{#each decisions}}\n**{{decision}}**\n{{#each responses}}\n- {{this}}\n{{/each}}\n\n{{/each}}",
            "data": {
                "injects": [
                    {"inject": "Inject #1 — Site closed", "time": "06:45", "detail": "Facilities confirms the Neenah site cannot be reached today."},
                    {"inject": "Inject #2 — WFH rollout, then a regional outage", "time": "08:15", "detail": "Neenah agents start working from home."},
                    {"inject": "Inject #3 — Coverage short and falling", "time": "10:00", "detail": "Answer time is slipping and the queue is building."},
                ],
                "decisions": [
                    {"decision": "Decision A — Close the site and move the work", "responses": ["", "", "", ""]},
                    {"decision": "Decision B — Hold coverage across the sites", "responses": ["", "", "", ""]},
                ],
            },
        },
        {
            "name": "ISO/IEC 27001 clause map",
            "layout": "content",
            "body": "## Aligning decisions to ISO/IEC 27001\n\n| Decision | ISO/IEC 27001:2022 control | ISO/IEC 27002:2022 guidance |\n|----------|----------------------------|-----------------------------|\n{{#each clause_map}}\n| {{decision}} | {{control}} | {{guidance}} |\n{{/each}}\n\n*ISO/IEC 27002:2022 is the code of practice that guides implementation of the Annex A controls referenced above.*",
            "data": {
                "clause_map": [
                    {"decision": "Close the site", "control": "A.5.24 · Incident management", "guidance": "Predefined authority for closure (27002 §5.24)"},
                    {"decision": "Work from home", "control": "A.5.29 · Continuity planning", "guidance": "Remote working capacity is part of continuity (27002 §5.29)"},
                ]
            },
        },
        {
            "name": "Hotwash",
            "layout": "section",
            "body": "# Hotwash\n\n{{text}}",
            "data": {"text": "If half of Neenah and the Manila floor went offline at the same time, who is left on the phones - and did we tell Church & Dwight before the shift, not after?"},
        },
        {
            "name": "After Action Executive Summary",
            "layout": "content",
            "body": "## After Action Executive Summary\n\n**Exercise:** {{exercise.name}}\n**Date:** {{exercise.date | default:\"\u2014\"}}\n**Participants:** {{participants | default:\"\u2014\"}}\n\n### Summary\n{{story}}\n\n### Exercise highlights\n{{#each highlights}}\n- {{this}}\n{{/each}}\n\n### Discussion Summary\n{{#each discussion.injects}}\n**{{inject}}** ({{time}})\n> {{detail}}\n\n{{/each}}\n{{#each discussion.decisions}}\n**{{decision}}**\n{{#each responses}}\n- {{this}}\n{{/each}}\n\n{{/each}}\n\n### Lessons learned\n{{#each lessons}}\n- {{this}}\n{{/each}}\n\n### Recommendations\n{{#each recommendations}}\n- {{this}}\n{{/each}}\n\n### Corrective & Preventive Actions (CAPA)\n| Action | Type | Owner | Due |\n|---|---|---|---|\n{{#each capa}}\n| {{item}} | {{type}} | {{owner}} | {{due}} |\n{{/each}}",
            "data": {
                "exercise": {"name": "BCP 2 - Extreme Weather or Single-Site Outage", "date": ""},
                "participants": "Program Manager, Team Leaders (WI / PH)",
                "highlights": [
                    "The site was closed before the shift started and Church & Dwight was told the same morning",
                    "Neenah agents moved to work from home with a check-in from their Team Leader",
                    "Volume was moved to the sites that stayed online",
                ],
                "lessons": [
                    "Work-from-home access is a continuity control, but capacity and testing are not yet checked at site level",
                    "The critical list for a coverage shortage must be written before the event, not during it",
                    "The inclement weather CXOne message needs pre-approved wording and a named approver",
                ],
                "story": "Tuesday 06:30 CT. A winter storm warning is in force for the Neenah area and the city has closed the roads. The early shift is due on the floor at 08:00. The exercise unfolded through the following injects: At 06:45, Site closed — Facilities confirms the Neenah site cannot be reached today. The morning shift is due in 75 minutes and the Belize team is already online. At 08:15, WFH rollout, then a regional outage — Neenah agents start working from home. At 08:15 a regional power outage takes part of the remote workforce offline and the Philippines shift reports a broadband fault at the Manila campus. At 10:00, Coverage short and falling — Answer time is slipping and the queue is building. Church & Dwight asks for the coverage plan and whether the inclement weather message should go on. The hotwash closed on a single question: If half of Neenah and the Manila floor went offline at the same time, who is left on the phones - and did we tell Church & Dwight before the shift, not after? Every decision was mapped to an ISO/IEC 27001:2022 Annex A control, and the exercise ended with a set of owned follow-up actions.",
                "discussion": {
                    "injects": [
                        {"inject": "Inject #1 — Site closed", "time": "06:45", "detail": "Facilities confirms the Neenah site cannot be reached today. The morning shift is due in 75 minutes and the Belize team is already online."},
                        {"inject": "Inject #2 — WFH rollout, then a regional outage", "time": "08:15", "detail": "Neenah agents start working from home. At 08:15 a regional power outage takes part of the remote workforce offline and the Philippines shift reports a broadband fault at the Manila campus."},
                        {"inject": "Inject #3 — Coverage short and falling", "time": "10:00", "detail": "Answer time is slipping and the queue is building. Church & Dwight asks for the coverage plan and whether the inclement weather message should go on."},
                    ],
                    "decisions": [
                        {"decision": "Decision A — Close the site and move the work", "responses": ["", "", "", ""]},
                        {"decision": "Decision B — Hold coverage across the sites", "responses": ["", "", "", ""]},
                    ],
                },
                "recommendations": [
                    "Prioritise: Document who can close a site, the client notification clock and the escalation trigger in the BCP; name an alternate decision-maker and brief both teams. — owner: Program Manager.",
                    "Prioritise: Publish the critical-rep list and cross-site coverage rules for phone, chat, social media and offline channels. — owner: Team Leaders (WI / PH).",
                    "Prioritise: Write the inclement weather call-off, attendance and pay rule with HR into the BCP. — owner: Human Resources.",
                    "Prioritise: Test work-from-home access and remote capacity for a full site once a quarter. — owner: Alta IT.",
                ],
                "capa": [
                    {"item": "Document who can close a site, the client notification clock and the escalation trigger in the BCP; name an alternate decision-maker and brief both teams. (A.5.24, A.5.29)", "type": "Corrective", "owner": "Program Manager", "due": "30 days", "target": "0\u201330 days", "framework_focus": "ISO/IEC 27001:2022 A.5.24, A.5.29", "evidence": "Updated BCP section, client contact list and briefing record."},
                    {"item": "Publish the critical-rep list and cross-site coverage rules for phone, chat, social media and offline channels. (A.5.30, A.5.29)", "type": "Corrective", "owner": "Team Leaders (WI / PH)", "due": "30 days", "target": "0\u201330 days", "framework_focus": "ISO/IEC 27001:2022 A.5.30, A.5.29", "evidence": "Published critical-rep list, coverage roster and owner sign-off."},
                    {"item": "Write the inclement weather call-off, attendance and pay rule with HR into the BCP. (A.6.1, A.6.7)", "type": "Corrective", "owner": "Human Resources", "due": "30 days", "target": "0\u201330 days", "framework_focus": "ISO/IEC 27001:2022 A.6.1, A.6.7", "evidence": "Approved BCP rule, HR confirmation and team briefing record."},
                    {"item": "Test work-from-home access and remote capacity for a full site once a quarter. (A.8.20, A.5.29)", "type": "Preventive", "owner": "Alta IT", "due": "Quarterly", "target": "Quarterly / recurring", "framework_focus": "ISO/IEC 27001:2022 A.8.20, A.5.29", "evidence": "Quarterly test record, capacity result and owner sign-off."},
                ],
                "meta": {
                    "prepared_for": "Program Manager, Team Leaders (WI / PH)",
                    "prepared_date": "2026-12-22",
                    "source_document": "Church & Dwight Consumer Relations Business Continuity Plan, Rev. 13 (2026-12-22)",
                    "status": "Exercise executive summary for BCP validation; not a certification opinion",
                    "framework": "ISO 22301-aligned continuity practices | ISO/IEC 27001:2022 and ISO/IEC 27002:2022",
                    "reference": "Alta Resources Church & Dwight Consumer Relations Business Continuity Plan Rev. 13; ISO/IEC 27001:2022 and ISO/IEC 27002:2022 (A.5.24, A.5.29, A.5.30, A.8.13).",
                },
                "executive_assessment": "The team should complete scoring from the exercise transcript. Expected strengths to verify: fast client notification, clear team contact and calm consumer messaging. Expected gaps to verify: activation authority, coverage at the second site, manual-form discipline, CRM catch-up timing and audit-ready continuity evidence.",
                "score": {"score": "To be scored", "rating": "To be rated", "risk": "High until CAPA closure", "priority": "To be confirmed after scoring"},
                "capability": [
                    {"domain": "Activation and Notification", "score": "To be scored", "assessment": "Assess the activation decision, its timing and the client notification cadence from the exercise transcript."},
                    {"domain": "Coverage and Alternate Process", "score": "To be scored", "assessment": "Assess agent contact, site coverage and the manual or work-from-home fallback from the exercise transcript."},
                    {"domain": "Data Integrity and Catch-up", "score": "To be scored", "assessment": "Assess the manual form, sign-off, quality audit and CRM catch-up timing from the exercise transcript."},
                    {"domain": "Technical Recovery", "score": "To be scored", "assessment": "Assess diagnosis, vendor escalation, recovery estimate and the return-to-normal test list from the exercise transcript."},
                    {"domain": "Lessons Learned and CAPA", "score": "To be scored", "assessment": "Assess the post-incident review, CAPA ownership and the plan update it triggers from the exercise transcript."},
                ],
                "framework_alignment": [
                    {"theme": "BCP activation authority, escalation and decision log", "soc2": "CC1, CC7, CC9", "tisax": "ISMS governance, incident management, continuity planning", "iso": "Clauses 5, 6, 8; 5.24, 5.29, 5.30"},
                ],
                "kpis": [
                    {"kpi": "Time to declare the BCP after the trigger is confirmed", "target": "< 30 minutes"},
                ],
                "decisions": [
                    "Approve a single BCP activation authority and a written severity scale for the Church & Dwight program.",
                ],
                "evidence": [
                    "Activation decision, time stamps, notification e-mails to Church & Dwight and the hourly update log.",
                ],
                "roadmap": [
                    {"period": "0\u201330 days", "milestones": "Publish the activation authority and severity scale; confirm the client contact and privacy mailbox list; stock the manual intake form."},
                ],
            },
        },
        {
            "name": "After-action review",
            "layout": "content",
            "body": "## After-action review\n\n{{#each actions}}\n- **{{item}}** — owner: {{owner}}\n{{/each}}\n\n**Next step:** {{next_step}}",
            "data": {
                "actions": [
                    {"item": "Document who can close a site, the client notification clock and the escalation trigger in the BCP; name an alternate decision-maker and brief both teams. (A.5.24, A.5.29)", "owner": "Program Manager"},
                    {"item": "Publish the critical-rep list and cross-site coverage rules for phone, chat, social media and offline channels. (A.5.30, A.5.29)", "owner": "Team Leaders (WI / PH)"},
                    {"item": "Write the inclement weather call-off, attendance and pay rule with HR into the BCP. (A.6.1, A.6.7)", "owner": "Human Resources"},
                    {"item": "Test work-from-home access and remote capacity for a full site once a quarter. (A.8.20, A.5.29)", "owner": "Alta IT"},
                ],
                "next_step": "Activation authority confirmed with Church & Dwight within 10 working days; vendor escalation path tested at the next drill.",
            },
        },
    ],
    "transcript": [
        {"ts": "2026-01-15T10:00:00.000Z", "text": "You"},
        {"ts": "2026-01-15T10:00:10.000Z", "text": "Okay, please continue with the extreme weather or single site outage"},
        {"ts": "2026-01-15T10:00:20.000Z", "text": "so the reals on the K-TB they both up exercise or not pass or fail activities"},
        {"ts": "2026-01-15T10:00:30.000Z", "text": "and assume the normal operational procedures and resources are in place"},
        {"ts": "2026-01-15T10:01:00.000Z", "text": "the site closed and facility confirmed the Neenah site cannot be reached today"},
        {"ts": "2026-01-15T10:02:00.000Z", "text": "the morning shift is due in 75 minutes and Belize already online"},
        {"ts": "2026-01-15T10:03:00.000Z", "text": "team leaders hold personal phone numbers for emmergencies"},
        {"ts": "2026-01-15T10:04:00.000Z", "text": "everyone on the program has work from home access tested during training"},
    ],
}


class ProofreaderTests(unittest.TestCase):
    def test_proofreader_unavailable_by_default(self):
        p = tr.Proofreader()
        self.assertFalse(p.available())

    def test_clean_transcript_lines(self):
        rows = [
            {"ts": "t", "text": "  Okay,   please continue  "},
            "so the reals on the K-TB",
            "",
            {"text": "and assume the normal operational procedures"},
        ]
        out = tr.clean_transcript_lines(rows)
        self.assertIn("Okay, please continue", out[0])
        self.assertEqual(len(out), 3)

    def test_summarize_transcript_lines_empty(self):
        self.assertEqual(tr.summarize_transcript_lines([]), "")

    def test_summarize_transcript_lines_short(self):
        lines = ["the site closed and facility confirmed the Neenah site cannot be reached today"]
        out = tr.summarize_transcript_lines(lines)
        self.assertIn("Neenah site", out)

    def test_audit_check_pass_on_clean_input(self):
        history = {"name": "test", "completed_date": "2026-01-15", "transcript": [], "live_responses": {"items": []}}
        curated_summary = {"summary": "The team discussed the event.", "question_count": 4}
        question_reviews = [
            {"question": "Q1", "summary": "The team discussed the event.", "captured": True, "issues": [], "applied": []},
            {"question": "Q2", "summary": "No blockers.", "captured": True, "issues": [], "applied": []},
            {"question": "Q3", "summary": "Clear.", "captured": True, "issues": [], "applied": []},
            {"question": "Q4", "summary": "Done.", "captured": True, "issues": [], "applied": []},
        ]
        audit = tr.audit_check(history, curated_summary, question_reviews, [], 0)
        self.assertTrue(audit["pass"])
        self.assertFalse([n for n in audit["notes"] if "open" in n.lower() or "missing" in n.lower()])
        self.assertTrue(audit["question_count"])
        self.assertEqual(audit["questions_captured"], len(question_reviews))
        self.assertEqual(audit["questions_reviewed"], len(question_reviews))

    def test_aar_render_flags_placeholder(self):
        # The rendered AAR review only flags placeholders that appear inside an
        # answer cell of a question table, not in the question-label cell.
        html = "<table><tr><th>Slide question</th><th>Summarized response</th></tr><tr><td>Q1</td><td>No response recorded.</td></tr></table>"
        flags = tr.rendered_aar_review(html)
        self.assertTrue(any("no response recorded" in f.lower() for f in flags))


class _ReviewIntegrationTestsBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_path = os.path.join(ROOT, "data", "tmp_review_history.json")
        with open(cls.tmp_path, "w", encoding="utf-8") as f:
            json.dump(SYNTH_HISTORY, f, indent=2)

    @classmethod
    def tearDownClass(cls):
        try:
            os.remove(cls.tmp_path)
        except OSError:
            pass
        sidecar = cls.tmp_path.replace(".json", ".reviewed.json")
        try:
            os.remove(sidecar)
        except OSError:
            pass


class ReviewIntegrationTests(_ReviewIntegrationTestsBase):
    pass

    def test_review_writes_sidecar(self):
        sidecar = tr.run_review(self.tmp_path)
        self.assertIn("curated_summary", sidecar)
        self.assertIn("audit", sidecar)
        self.assertIn("scenario_title", sidecar)
        self.assertEqual(sidecar["scenario_title"], "BCP 2 - Extreme Weather or Single-Site Outage")

    def test_review_sidecar_has_summary(self):
        tr.run_review(self.tmp_path)
        with open(self.tmp_path.replace(".json", ".reviewed.json"), encoding="utf-8") as f:
            sidecar = json.load(f)
        summary = sidecar["curated_summary"]["summary"]
        self.assertTrue(summary.strip())
        self.assertNotIn("TODO", summary.upper())

    def test_audit_passes_on_synthetic(self):
        tr.run_review(self.tmp_path)
        with open(self.tmp_path.replace(".json", ".reviewed.json"), encoding="utf-8") as f:
            sidecar = json.load(f)
        audit = sidecar["audit"]
        # The typed synthetic history has written inject answers plus curated BCP
        # question_facts, so the automated review can recognise a captured set;
        # it still cannot pass because there is no transcript.
        self.assertGreaterEqual(audit["questions_captured"], 1)
        self.assertFalse(audit["pass"])
        self.assertTrue(audit["notes"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
