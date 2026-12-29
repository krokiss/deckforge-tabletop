"""Validate curated AAR coverage.

Run with:  python tests/validate_coverage.py
Prints PASS/FAIL per scenario and exits 0 only when all pass.

Checks that curated scenarios carry real coverage: no TODO text, no empty
question_facts lists, and non-empty domain highlights.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import bcp
import scenarios


def _has_todo(obj):
    if isinstance(obj, str):
        return "TODO" in obj.upper()
    if isinstance(obj, dict):
        return any(_has_todo(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_has_todo(x) for x in obj)
    return False


def _validate_coverage(cur):
    errs = []
    # TODO text anywhere in the curated data.
    if _has_todo(cur):
        errs.append("contains TODO text")

    # Domain highlights must be present and non-empty.
    dh = cur.get("domain_highlights")
    if not isinstance(dh, dict) or not dh:
        errs.append("missing or empty domain_highlights")
    else:
        for k, v in dh.items():
            if not isinstance(v, list) or not v or any(not str(s).strip() for s in v):
                errs.append("empty domain_highlights entry: %s" % k)

    # question_facts: empty lists are not allowed when the key is present.
    if "question_facts" in cur:
        qf = cur.get("question_facts")
        if not isinstance(qf, list) or not qf:
            errs.append("empty question_facts")
        else:
            for i, e in enumerate(qf):
                if not isinstance(e, dict):
                    errs.append("question_facts[%d]: not a dict" % i)
                    continue
                text = e.get("text")
                if not isinstance(text, str) or not text.strip():
                    errs.append("question_facts[%d]: missing text" % i)
                if _has_todo(e):
                    errs.append("question_facts[%d]: contains TODO" % i)
    return errs


def main():
    failures = []
    titles = [s.get("title") for s in (bcp.BCP_SCENARIOS or [])]
    try:
        from scenarios import SCENARIOS as _S
        bcp_set = {s.get("title") for s in (bcp.BCP_SCENARIOS or [])}
        titles += [s.get("title") for s in (_S or [])
                   if s.get("title") not in bcp_set]
    except Exception:
        pass
    seen = set()
    uniq = []
    for t in titles:
        if t in seen:
            continue
        seen.add(t)
        uniq.append(t)
    titles = uniq

    bcp_titles = {s.get("title") for s in (bcp.BCP_SCENARIOS or [])}

    for title in titles:
        if not title:
            continue
        cur = scenarios.curated_for_scenario(title)
        if cur is None:
            print("SKIP (uncurated): %s" % title)
            continue
        errs = _validate_coverage(cur)
        if errs:
            failures.append("%s:" % title)
            for e in errs:
                failures.append("   - " + e)
        else:
            print("OK: %s" % title)

    if failures:
        print("FAIL")
        for f in failures:
            print(" -", f)
        return 1
    print("PASS: all curated scenarios have coverage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
