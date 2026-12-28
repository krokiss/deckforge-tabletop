"""Draft curated question facts from a saved exercise history file.

Usage:  python draft_curated.py path/to/history.json

Prints a JSON list of draft question_facts entries to stdout.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import analyzer


def main():
    if len(sys.argv) < 2:
        print("usage: python draft_curated.py <history.json>", file=sys.stderr)
        return 2
    path = sys.argv[1]
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    slides = d.get("slides") or []
    transcript = d.get("transcript") or []
    # Resolve curated (ASR fixes etc.) from the scenario title when possible.
    cur = None
    try:
        import scenarios as _scn
        title = ""
        for sl in slides:
            if str(sl.get("name", "")).strip() == "Title":
                title = str(((sl.get("data") or {}).get("scenario") or {}).get("title") or "").strip()
                break
        if title:
            cur = _scn.curated_for_scenario(title)
    except Exception:
        cur = None
    drafts = analyzer.draft_question_facts(slides, transcript, curated=cur)
    print(json.dumps(drafts, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
