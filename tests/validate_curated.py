"""Validate curated AAR data for all scenarios.

Run with:  python tests/validate_curated.py
Prints PASS/FAIL per scenario and exits 0 only when all pass.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import analyzer
import bcp
import scenarios


def validate_asr_fixes(fixes):
    errs = []
    for i, item in enumerate(fixes or []):
        if isinstance(item, (list, tuple)):
            if len(item) < 2:
                errs.append("asr_fixes[%d]: needs 2 items" % i)
                continue
            pat, repl = item[0], item[1]
        elif isinstance(item, dict):
            pat = item.get("pattern") or item.get("pat")
            repl = item.get("replacement") or item.get("repl")
            if pat is None or repl is None:
                errs.append("asr_fixes[%d]: missing pattern/replacement" % i)
                continue
        else:
            errs.append("asr_fixes[%d]: bad type" % i)
            continue
        try:
            re.compile(str(pat))
        except re.error as e:
            errs.append("asr_fixes[%d]: bad regex: %s" % (i, e))
    return errs


def validate_domain_rules(rules):
    errs = []
    for i, r in enumerate(rules or []):
        if not isinstance(r, dict):
            errs.append("domain_rules[%d]: not a dict" % i)
            continue
        keys = r.get("keys") or r.get("domains") or []
        terms = r.get("terms") or []
        actions = r.get("actions") or r.get("capa") or []
        if not keys:
            errs.append("domain_rules[%d]: empty keys" % i)
        if not terms:
            errs.append("domain_rules[%d]: empty terms" % i)
        if not actions:
            errs.append("domain_rules[%d]: empty actions" % i)
        for j, a in enumerate(actions):
            if not isinstance(a, dict) or not a.get("item"):
                errs.append("domain_rules[%d].actions[%d]: missing item" % (i, j))
    return errs


def validate_domain_highlights(dh):
    errs = []
    if not isinstance(dh, dict):
        return ["domain_highlights: not a dict"]
    for k, v in dh.items():
        if not isinstance(v, list) or not v:
            errs.append("domain_highlights[%s]: empty or not a list" % k)
            continue
        for s in v:
            if not isinstance(s, str) or not s.strip():
                errs.append("domain_highlights[%s]: empty entry" % k)
    return errs


def validate_question_facts(qf):
    errs = []
    for i, e in enumerate(qf or []):
        if not isinstance(e, dict):
            errs.append("question_facts[%d]: not a dict" % i)
            continue
        text = e.get("text")
        if not isinstance(text, str) or not text.strip():
            errs.append("question_facts[%d]: missing text" % i)
        for key in ("all", "any", "speech"):
            val = e.get(key)
            if val is not None and not isinstance(val, list):
                errs.append("question_facts[%d].%s: not a list" % (i, key))
    return errs


def check_highlights_produce(cur, cap_rows):
    """Run analyzer to ensure curated highlights are non-empty."""
    errs = []
    talk = None
    try:
        # Use a minimal call to _capability_rows with empty evidence.
        hits = {}
        evidence = []
        rows = analyzer._capability_rows(cap_rows, evidence, hits, 3,
                                        segments=[], speech_text="", curated=cur)
        for r in rows:
            h = (r.get("highlight") or "").strip()
            if not h or h.startswith("No direct evidence"):
                errs.append("empty highlight for domain: %s" % r.get("domain"))
    except Exception as e:
        errs.append("analyzer check failed: %s" % e)
    return errs


def main():
    failures = []
    titles = [s.get("title") for s in (bcp.BCP_SCENARIOS or [])]
    try:
        from scenarios import SCENARIOS as _S
        # SCENARIOS already includes BCP scenarios; only add non-BCP titles.
        bcp_set = {s.get("title") for s in (bcp.BCP_SCENARIOS or [])}
        titles += [s.get("title") for s in (_S or [])
                   if s.get("title") not in bcp_set]
    except Exception:
        pass
    # de-duplicate while preserving order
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
        is_bcp = title in bcp_titles

        # BCP scenarios must have curated data.
        if is_bcp and cur is None:
            failures.append("%s: missing curated data" % title)
            continue

        if cur is None:
            # Uncurated scenario: allowed.
            print("SKIP (uncurated): %s" % title)
            continue

        errs = []
        errs += validate_asr_fixes(cur.get("asr_fixes"))
        errs += validate_domain_rules(cur.get("domain_rules"))
        if "domain_highlights" in cur:
            errs += validate_domain_highlights(cur.get("domain_highlights"))
        if "question_facts" in cur:
            errs += validate_question_facts(cur.get("question_facts"))

        # Check highlights produce non-empty output for BCP scenarios.
        if is_bcp and cur.get("domain_highlights"):
            cap_rows = bcp.BCP_CAPABILITY_DEFAULT
            errs += check_highlights_produce(cur, cap_rows)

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
    print("PASS: all curated entries valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
