#!/usr/bin/env python3
"""CI gate: run the transcript review on every completed exercise and fail the
job when any AAR is not audit-ready.

Usage:
    python tests/audit_ready.py            # review history that has no sidecar
    python tests/audit_ready.py --all      # review all history, including
                                           # re-reviewing existing sidecars

The history files under data/history are the exercise transcripts. The
transcript reviewer writes a .reviewed.json sidecar next to each history file
so the AAR does not need the transcript to stay available after the exercise.
This CI step fails when the audit checklist for any run reports:

- an empty curated transcript summary
- a question with no captured response or summary
- a rendered AAR with placeholder or uncaptured answer cells

The rule applies only to records with aar_version >= 2 (the deck-first AAR).
Older records (no aar_version, or version below 2) keep their legacy AAR
format. The gate reports them as legacy and skips them, so it does not fail
on history that is intentionally left unchanged.

When run with --all, the step also re-checks sidecars that already exist. That
is useful when the reviewer itself changes and older sidecars need a fresh pass.

A sidecar records the SHA-256 of the history file it reviewed. When the
history file changed after the review, or when an old sidecar has no
fingerprint, the sidecar is stale. The gate then runs the review again on the
current history file instead of using the old audit result.
"""

import argparse
import glob
import json
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import server
import transcript_review as tr

HISTORY_DIR = os.path.join(ROOT, "data", "history")


def is_sidecar(path):
    return os.path.basename(path).endswith(".reviewed.json")


def load_history(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def audit_from_sidecar(sidecar_path):
    with open(sidecar_path, encoding="utf-8") as f:
        sidecar = json.load(f)
    audit = sidecar.get("audit")
    if not isinstance(audit, dict):
        raise ValueError("sidecar missing valid audit section: %s" % sidecar_path)
    return audit


def review_history(history_path):
    sidecar_path = os.path.splitext(history_path)[0] + ".reviewed.json"
    if os.path.isfile(sidecar_path):
        if not tr.sidecar_stale(history_path):
            return audit_from_sidecar(sidecar_path)
        print("[audit_ready] %s: review sidecar is stale, re-reviewing"
              % os.path.basename(history_path))
    sidecar = tr.run_review(history_path)
    return sidecar["audit"]


def history_aar_version(history_path):
    """Read the AAR version of a history record. Missing means legacy (0)."""
    data = load_history(history_path)
    raw = data.get("aar_version")
    if raw is None:
        raw = data.get("aarVersion")
    try:
        return int(raw or 0)
    except (TypeError, ValueError):
        return 0


def is_legacy_version(version):
    """Only version 2 and later use the deck-first AAR audit rule."""
    return version < 2


def aar_fails(audit):
    """Return (fails, reason) for the audit checklist."""
    if not audit.get("pass"):
        notes = audit.get("notes") or []
        reason = "; ".join(notes)
        if not reason:
            reason = "audit not passed"
        return True, reason
    return False, ""


def main(argv=None):
    ap = argparse.ArgumentParser(description="CI audit-ready gate for completed exercises")
    ap.add_argument("--all", action="store_true", help="re-review every history file, including existing sidecars")
    args = ap.parse_args(argv)

    names = sorted(glob.glob(os.path.join(HISTORY_DIR, "*.json")))
    if not names:
        print("no history files found in %s" % HISTORY_DIR, file=sys.stderr)
        return 2

    names = [n for n in names if not is_sidecar(n)]
    if not names:
        print("no history files found (only sidecars present)", file=sys.stderr)
        return 2

    failures = []
    total = len(names)
    audited = 0
    legacy = []

    for path in names:
        base = os.path.basename(path)
        try:
            version = history_aar_version(path)
        except Exception as exc:
            failures.append((base, "cannot read history: %s" % exc))
            print("[audit_ready] %s: FAIL - cannot read history: %s" % (base, exc))
            continue

        if is_legacy_version(version):
            legacy.append((base, version))
            print("[audit_ready] %s: legacy (aar_version=%d), skipped" % (base, version))
            continue

        try:
            audit = review_history(path)
        except Exception as exc:
            failures.append((base, "review raised: %s" % exc))
            continue

        audited += 1
        if audit.get("pass"):
            print("[audit_ready] %s: pass" % base)
            continue

        fails, reason = aar_fails(audit)
        if fails:
            failures.append((base, reason))
            print("[audit_ready] %s: FAIL - %s" % (base, reason))
        else:
            print("[audit_ready] %s: pass" % base)

    print("")
    print("audited %d version 2 history file(s); %d legacy record(s) skipped" % (audited, len(legacy)))

    if failures:
        print("audit-ready gate FAILED for %d file(s):" % len(failures))
        for base, reason in failures:
            print("  - %s: %s" % (base, reason))
        return 1

    if audited == 0:
        print("audit-ready gate passed: no version 2 AARs to audit (all %d record(s) are legacy)" % len(legacy))
    else:
        print("audit-ready gate passed: all reviewed AARs are audit-ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
