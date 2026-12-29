"""Small local regression check for a Business Operations AAR (Vishing Attack).

Run with:  python tests/bo_regression_check.py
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
                    "2026-12-29_table-top-exercise-vishing-attack-synthetic.json")
TITLE = "Vishing Attack"


def main():
    failures = []
    if not os.path.exists(PATH):
        print("SKIP: BO history not available")
        return 0
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)

    cur = scenarios.curated_for_scenario(TITLE)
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

    if full and "No response recorded" in full:
        failures.append("'No response recorded' found in AAR")

    r = talk["responses"]
    # synthetic run has no written answers; just ensure the field is present
    if "total" not in r:
        failures.append("responses summary missing 'total'")

    if len(q) != 11:
        failures.append("expected 11 questions, got %d" % len(q))
    for row in q:
        if not row["captured"]:
            failures.append("uncaptured question: %s" % row["question"])
        if "No response recorded." in row["summary"]:
            failures.append("placeholder in summary: %s" % row["question"])

    if len(talk["capa"]) != 5:
        failures.append("expected 5 CAPA, got %d" % len(talk["capa"]))

    if not (full and "2027-01-28" in full):
        failures.append("missing CAPA deadline 2027-01-28")

    if err:
        failures.append("AAR error: %s" % err)

    if failures:
        print("FAIL")
        for f in failures:
            print(" -", f)
        return 1
    print("PASS: all BO AAR regression checks passed")
    print("  - no 'No response recorded'")
    print("  - 11 clean question summaries")
    print("  - 5 CAPA rows with deadline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
PY