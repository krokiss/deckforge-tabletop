"""One-off: wire the Church & Dwight BCP scenario group into the catalog, the
deck generator and the persisted decks, and add the BCP group to the dashboard.
Idempotent."""

import io
import json
import os
import time
import uuid

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(p):
    return io.open(p, encoding="utf-8", newline="").read()


def write(p, s):
    io.open(p, "w", encoding="utf-8", newline="").write(s)


def patch_scenarios():
    p = os.path.join(ROOT, "scenarios.py")
    s = read(p)
    orig = s

    if "from bcp import" not in s:
        anchor = 'BO = "BUSINESS OPERATIONS"\n'
        add = (anchor +
               "\nfrom bcp import (BCP, BCP_SCENARIOS, BCP_OBJECTIVES, BCP_ROLES,\n"
               "                 BCP_META_DEFAULT, BCP_ASSESSMENT_DEFAULT, BCP_CAPABILITY_DEFAULT,\n"
               "                 BCP_FRAMEWORK_ALIGNMENT, BCP_KPIS, BCP_DECISIONS_REQUESTED,\n"
               "                 BCP_EVIDENCE_PACK, BCP_ROADMAP)\n")
        assert s.count(anchor) == 1
        s = s.replace(anchor, add)

    if "def _aar(cat):\n    return _BPO_AAR" in s:
        old = 'def _aar(cat):\n    return _BPO_AAR if cat == BO else _IT_AAR\n'
        new = ('# Church & Dwight BCP group: same AAR shape, continuity evidence and\n'
               '# notification clocks instead of malware and forensics.\n'
               '_BCP_AAR = {\n'
               '    "meta": BCP_META_DEFAULT,\n'
               '    "assessment": BCP_ASSESSMENT_DEFAULT,\n'
               '    "score": AAR_SCORE_DEFAULT,\n'
               '    "capability": BCP_CAPABILITY_DEFAULT,\n'
               '    "framework": BCP_FRAMEWORK_ALIGNMENT,\n'
               '    "kpis": BCP_KPIS,\n'
               '    "decisions": BCP_DECISIONS_REQUESTED,\n'
               '    "evidence": BCP_EVIDENCE_PACK,\n'
               '    "roadmap": BCP_ROADMAP,\n'
               '}\n\n\n'
               'def _aar(cat):\n'
               '    if cat == BCP:\n'
               '        return _BCP_AAR\n'
               '    return _BPO_AAR if cat == BO else _IT_AAR\n')
        assert s.count(old) == 1
        s = s.replace(old, new)

    if "_DEFAULT_ROLES[BCP]" not in s:
        anchor = "_CLAUSE_NOTE = ("
        add = ("_DEFAULT_OBJECTIVES[BCP] = BCP_OBJECTIVES\n"
               "_DEFAULT_ROLES[BCP] = BCP_ROLES\n\n")
        assert s.count(anchor) == 1
        s = s.replace(anchor, add + anchor)

    old_k = ('def _kicker(s):\n'
             '    kind = ("Business Continuity Tabletop" if s["category"] == BO\n'
             '            else "Cyber Incident Tabletop")\n'
             '    return ("%s \u00b7 ISO/IEC 27001:2022 & ISO/IEC 27002:2022 \u00b7 %s \u00b7 %s \u00b7 "\n'
             '            "90 minutes \u00b7 Facilitated discussion"\n'
             '            % (kind, s["category"].title(), s["difficulty"].title()))\n')
    new_k = ('def _kicker(s):\n'
             '    cat = s["category"]\n'
             '    if cat == BCP:\n'
             '        kind, label = "Business Continuity Tabletop", "Church & Dwight BCP"\n'
             '    elif cat == BO:\n'
             '        kind, label = "Business Continuity Tabletop", cat.title()\n'
             '    else:\n'
             '        kind, label = "Cyber Incident Tabletop", cat.title()\n'
             '    return ("%s \u00b7 ISO/IEC 27001:2022 & ISO/IEC 27002:2022 \u00b7 %s \u00b7 %s \u00b7 "\n'
             '            "90 minutes \u00b7 Facilitated discussion"\n'
             '            % (kind, label, s["difficulty"].title()))\n')
    if s.count(old_k) == 1:
        s = s.replace(old_k, new_k)

    if "SCENARIOS.extend(BCP_SCENARIOS)" not in s:
        anchor = "SCENARIO_DECKS = [_build_deck(s) for s in SCENARIOS]"
        assert s.count(anchor) == 1
        s = s.replace(anchor, "SCENARIOS.extend(BCP_SCENARIOS)\n\n" + anchor)

    if s != orig:
        write(p, s)
    return s != orig


def migrate_decks():
    """Add the BCP decks to data/decks.json so the running app serves them."""
    import exercises
    p = os.path.join(ROOT, "data", "decks.json")
    raw = read(p)
    crlf = "\r\n" in raw
    doc = json.loads(raw)
    have = {d.get("name") for d in doc.get("decks") or []}
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    added = []
    for dk in exercises.EXERCISE_DECKS:
        name = dk.get("name") or ""
        cat = (dk.get("meta") or {}).get("cat")
        if cat != "CHURCH & DWIGHT BCP" or name in have:
            continue
        rec = {
            "id": uuid.uuid4().hex[:12],
            "name": name,
            "slides": dk.get("slides") or [],
            "injects": dk.get("injects") or [],
            "meta": dk.get("meta") or {},
            "created": now,
            "updated": now,
        }
        doc["decks"].append(rec)
        have.add(name)
        added.append(name)
    if added:
        out = json.dumps(doc, ensure_ascii=False, indent=2)
        if crlf:
            out = out.replace("\n", "\r\n")
        write(p, out)
    return added


if __name__ == "__main__":
    print("scenarios.py patched:", patch_scenarios())
    print("decks added:", migrate_decks())
