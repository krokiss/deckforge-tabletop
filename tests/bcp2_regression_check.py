"""Small local regression check for the BCP 2 AAR.

Run with:  python tests/bcp2_regression_check.py
Prints PASS/FAIL for each check and exits 0 only when all pass.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import analyzer
import scenarios
import server

PATH = os.path.join(ROOT, "data", "history",
                    "2026-12-28_table-top-exercise-bcp-2-extreme-weather_0809d3348d34.json")

# Raw transcript fragments that must NOT appear in the clean AAR summary.
RAW_FRAGMENTS = [
    "That gives us a really good, quick way",
    "We have team members available in those",
    "I am the one that normally implement that",
]


def main():
    failures = []
    if not os.path.exists(PATH):
        print("SKIP: BCP 2 history not available")
        return 0
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)

    cur = scenarios.curated_for_scenario("BCP 2 - Extreme Weather or Single-Site Outage")
    aa = [s for s in d["slides"]
          if str(s.get("name", "")).startswith("After Action Executive")][0]
    cap_rows = aa["data"].get("capability") or []

    talk = analyzer.analyze(d["transcript"], d.get("live_responses"),
                            cap_rows, curated=cur)
    q = analyzer.capture_question_responses(d["slides"], d["transcript"],
                                           d.get("live_responses"), curated=cur)
    full, err = server.build_afteraction(
        d["name"], d["slides"], d.get("live_responses"),
        d.get("completed_date"), d.get("injects"), d["transcript"])

    # 1. no raw transcript fragments in clean summary bullets
    bullets = " ".join(talk["summary_bullets"])
    for frag in RAW_FRAGMENTS:
        if frag in bullets:
            failures.append("raw transcript fragment present: %s" % frag)

    # 2. no 'No response recorded' anywhere in the AAR
    if full and "No response recorded" in full:
        failures.append("'No response recorded' found in AAR")

    # 3. both written answers linked
    r = talk["responses"]
    if not (r["total"] == 2 and r["supported"] == 2 and r["missing"] == 0):
        failures.append("written answers not linked: %s" % r)

    # 4. clean question summaries: 11, all captured, none with placeholder
    if len(q) != 11:
        failures.append("expected 11 questions, got %d" % len(q))
    for row in q:
        if not row["captured"]:
            failures.append("uncaptured question: %s" % row["question"])
        if "No response recorded." in row["summary"]:
            failures.append("placeholder in summary: %s" % row["question"])

    # 5. seven CAPA rows with deadlines
    if len(talk["capa"]) != 7:
        failures.append("expected 7 CAPA, got %d" % len(talk["capa"]))
    for dl in ("2027-01-27", "2027-02-26", "2027-03-28"):
        if not (full and dl in full):
            failures.append("missing CAPA deadline %s" % dl)

    if err:
        failures.append("AAR error: %s" % err)

    if failures:
        print("FAIL")
        for f in failures:
            print(" -", f)
        return 1
    print("PASS: all BCP 2 AAR regression checks passed")
    print("  - no raw transcript fragments")
    print("  - no 'No response recorded'")
    print("  - both written answers linked (2/2)")
    print("  - 11 clean question summaries")
    print("  - 7 CAPA rows with deadlines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
PY