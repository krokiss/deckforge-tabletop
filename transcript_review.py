#!/usr/bin/env python3
"""Agentic transcript review for AAR preparation.

Runs a local proofreading pass over the exercise transcription, writes a
curated transcript summary plus a clean question-response table, and checks
that the result is suitable for an audit review (no TODO placeholders, no
empty question facts, highlights present).

Usage:
    python transcript_review.py <history.json>            # review one run
    python transcript_review.py --summary <history.json>  # print curated summary only
    python transcript_review.py --audit <history.json>    # print audit checklist only

The transcript stays in the exercise history file. The review writes its
output as a JSON sidecar next to the history file so the AAR builder can
consume a pre-reviewed, audit-ready transcript summary.

Requirements (install once):
    pip install language_tool_python
    # first run downloads LanguageTool; run once online before going fully offline

The app keeps everything local. No text leaves this machine.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import analyzer
import scenarios
import server


class Proofreader:
    """Local grammar and spelling review using LanguageTool when available."""

    def __init__(self):
        self._tool = None

    def available(self):
        return self._tool is not None

    def ensure(self):
        if self._tool is not None:
            return True
        try:
            import language_tool_python as _lt

            self._tool = _lt.LanguageTool("en-US")
            return True
        except Exception as e:
            print("[transcript_review] LanguageTool unavailable: %s" % e, file=sys.stderr)
            self._tool = False
            return False

    def check(self, text):
        """Return a list of {rule, message, replacements, offset, length}."""
        if not self.available():
            return []
        try:
            matches = self._tool.check(text)
        except Exception:
            return []
        out = []
        for m in matches:
            repl = getattr(m, "replacements", None) or []
            out.append({
                "rule": getattr(m, "ruleId", ""),
                "message": getattr(m, "message", ""),
                "replacements": list(repl) if repl else [],
                "offset": int(getattr(m, "offset", 0) or 0),
                "length": int(getattr(m, "length", 0) or 0),
            })
        return out

    def correct(self, text, accept_ratio=0.6):
        """Apply automatic corrections when most matches have a single clear replacement."""
        if not self.available() or not text:
            return text, []
        issues = self.check(text)
        if not issues:
            return text, []
        applied = []
        # Work backwards so offsets stay valid.
        buf = text
        for i, m in enumerate(sorted(issues, key=lambda x: -x["offset"])):
            if m["length"] <= 0:
                continue
            start = m["offset"]
            end = start + m["length"]
            if start < 0 or end > len(buf):
                continue
            frag = buf[start:end]
            if m["replacements"] and len(m["replacements"]) == 1:
                new_frag = m["replacements"][0]
                if new_frag and new_frag != frag:
                    buf = buf[:start] + new_frag + buf[end:]
                    applied.append({"offset": start, "before": frag, "after": new_frag, "rule": m["rule"]})
        return buf, applied

    def close(self):
        if getattr(self._tool, "is_enabled", None):
            try:
                self._tool.disable()
            except Exception:
                pass
        self._tool = None


def clean_transcript_lines(transcript):
    """Return a list of clean spoken sentences from the raw transcript items."""
    lines = []
    for item in (transcript or []):
        if isinstance(item, dict):
            text = item.get("text")
        else:
            text = item
        text = analyzer.clean(text)
        if text:
            lines.append(text)
    return lines


def summarize_transcript_lines(lines, curated=None, scenario_title=None):
    """Synthesize a short executive summary from the clean spoken lines.

    Uses analyzer pick_points when enough evidence exists, otherwise falls back
    to the first few clean lines. Never invents content.
    """
    if not lines:
        return ""
    pts = analyzer._pick_points(lines)[:5]
    if pts:
        segs = [analyzer._trim_sentence(p, 240) for p in pts]
        return " ".join(segs)
    head = [analyzer._trim_sentence(l, 200) for l in lines[:6] if len(l.split()) >= 5]
    return " ".join(head)


def review_transcript_grammar(lines, proofreader, max_combined=900):
    """Run grammar and spelling review over the transcript, returning per-line issues."""
    issues_by_line = []
    combined = " ".join(lines)
    if len(combined.split()) > max_combined:
        # Review in chunks so LanguageTool stays responsive and offsets stay meaningful.
        chunk = []
        count = 0
        for line in lines:
            chunk.append(line)
            count += len(line.split())
            if count >= max_combined:
                issues_by_line.append((chunk, proofreader.check(" ".join(chunk))))
                chunk = []
                count = 0
        if chunk:
            issues_by_line.append((chunk, proofreader.check(" ".join(chunk))))
    else:
        issues_by_line.append((lines, proofreader.check(combined)))
    return issues_by_line


def select_reviewed_sentences(lines, curated=None, scenario_title=None, proofreader=None):
    """Pick the cleanest sentences for the AAR executive summary after review.

    Grammar issues are noted but the sentences are still usable unless they are
    placeholder filler. The review returns the chosen sentences plus a count of
    remaining issues so the audit check can flag heavy error rates.
    """
    if not lines:
        return [], 0
    chosen = analyzer._pick_points(lines)[:5]
    if not chosen:
        chosen = [l for l in lines if len(l.split()) >= 5][:5]
    total_issues = 0
    if proofreader and proofreader.available():
        for chunk, issues in review_transcript_grammar(lines, proofreader, max_combined=1200):
            total_issues += len(issues)
    return chosen, total_issues


def build_question_reviews(slides, transcript, curated, live_responses, proofreader):
    """Review the AAR question-response summaries for grammar and spelling.

    Returns one review record per slide question: the raw summary, detected issues,
    and an auto-corrected candidate when the correction is safe.
    """
    rows = analyzer.capture_question_responses(slides, transcript, live_responses, curated=curated)
    out = []
    flat = []
    for r in rows:
        summary = r.get("summary", "")
        issues = proofreader.check(summary) if proofreader and proofreader.available() else []
        corrected, applied = proofreader.correct(summary) if proofreader and proofreader.available() else (summary, [])
        flat.append({"question": r.get("question"), "summary": summary, "captured": r.get("captured", False), "written": r.get("written", False), "spoken": r.get("spoken", False), "issues": issues, "corrected": corrected, "applied": applied})
    return flat


def rendered_aar_review(full_html):
    """Quick heuristic review of the rendered AAR HTML for obvious defects."""
    flags = []
    if not full_html:
        flags.append("aar_html empty")
        return flags
    lower = full_html.lower()
    if "todo" in lower:
        flags.append("aar_html contains TODO")
    # Collect every question-response table in the AAR.
    tbl_regions = []
    pos = -1
    label = "slide questions and summarized responses"
    while True:
        start = lower.find(label, pos + 1 if pos >= 0 else 0)
        if start < 0:
            break
        end = lower.find("</table>", start)
        if end >= 0:
            tbl_regions.append((start, end))
            pos = end
        else:
            break
    if not tbl_regions:
        t0 = lower.find("slide question")
        if t0 >= 0:
            t1 = lower.find("</table>", t0)
            if t1 >= 0:
                tbl_regions.append((t0, t1))
    answer_cells = []
    for start, end in tbl_regions:
        region = full_html[start:end]
        import re as _re
        cells = _re.findall(r"<td>(.*?)</td>", region, _re.S)
        # Cells alternate question, answer, question, answer...
        for idx in range(1, len(cells), 2):
            answer_cells.append(cells[idx])
    if not answer_cells:
        flags.append("aar_html has no answer cells in the question table")
        return flags
    # Placeholder answers should not appear as real answers.
    placeholders = ("no response recorded", "no response captured", "none recorded", "not recorded", "n/a", "none")
    all_answers = "".join(answer_cells).lower()
    if "no response was captured" in all_answers:
        flags.append("aar_html has uncaptured question rows")
    for ph in placeholders:
        if ph in all_answers:
            flags.append("aar_html question table contains placeholder '%s'" % ph)
    return flags


def audit_check(history, curated_summary, question_reviews, aar_flags, transcript_issues):
    """Return an audit checklist dict for the reviewed AAR."""
    captured_count = sum(1 for r in question_reviews if r.get("captured"))
    written_count = sum(1 for r in question_reviews if r.get("written"))
    check = {
        "exercise": history.get("name"),
        "completed_date": history.get("completed_date"),
        "transcript_lines": len(history.get("transcript") or []),
        "written_responses": len(history.get("live_responses", {}).get("items") or []),
        "transcript_issues_count": transcript_issues,
        "curated_summary_present": bool(curated_summary.get("summary").strip()),
        "curated_summary_length_words": len(curated_summary.get("summary", "").split()),
        "question_count": len(question_reviews),
        "questions_reviewed": len(question_reviews),
        "questions_captured": captured_count,
        "questions_with_written_responses": written_count,
        "questions_with_grammar_issues": sum(1 for r in question_reviews if r.get("issues")),
        "questions_auto_corrected": sum(1 for r in question_reviews if r.get("applied")),
        "aar_html_flags": aar_flags,
        "pass": False,
        "notes": [],
    }
    if not curated_summary.get("summary").strip():
        check["notes"].append("Curated transcript summary is empty.")
    if not check["question_count"]:
        check["notes"].append("No slide questions found for review.")
    if captured_count == 0:
        check["notes"].append("No slide questions captured a response or summary.")
    if check["questions_with_grammar_issues"] > len(question_reviews) * 0.25:
        check["notes"].append("High grammar-issue rate in question summaries; manual review advised.")
    if aar_flags:
        check["notes"].append("AAR render flags: " + "; ".join(aar_flags))
    if not check["notes"]:
        check["notes"].append("No blockers found in automated review.")
    check["pass"] = (not aar_flags and capture_ok(check) and bool(curated_summary.get("summary").strip()))
    return check


def capture_ok(check):
    """An AAR is audit-ready when every question has a captured response or summary."""
    if check["question_count"] == 0:
        return False
    return check["questions_captured"] == check["question_count"]


def run_review(history_path):
    """Review one exercise history file and write a sidecar JSON next to it."""
    with open(history_path, encoding="utf-8") as f:
        history = json.load(f)

    slides = history.get("slides") or []
    transcript = history.get("transcript") or []
    live_responses = history.get("live_responses") or {}

    # Resolve curated data from the scenario title.
    title = ""
    for sl in slides:
        if str(sl.get("name", "")).strip() == "Title":
            d = (sl.get("data") or {}) if isinstance(sl, dict) else {}
            title = str((d.get("scenario") or {}).get("title") or "").strip()
            break
    if not title:
        title = str(history.get("name", "")).replace("Table Top Exercise · ", "").strip()
    curated = {}
    try:
        curated = scenarios.curated_for_scenario(title) or {}
    except Exception:
        curated = {}

    proofreader = Proofreader()
    proofreader.ensure()

    lines = clean_transcript_lines(transcript)
    curated_sentences, transcript_issue_count = select_reviewed_sentences(lines, curated=curated, scenario_title=title, proofreader=proofreader)
    curated_summary = {
        "summary": summarize_transcript_lines(lines, curated=curated, scenario_title=title),
        "review_sentences": curated_sentences,
        "transcript_issue_count": transcript_issue_count,
    }

    question_reviews = build_question_reviews(slides, transcript, curated, live_responses, proofreader)

    full, err = server.build_afteraction(
        history.get("name"), slides, live_responses,
        history.get("completed_date"), history.get("injects"), transcript,
    )
    aar_flags = rendered_aar_review(full) if err is None else ["aar_build_error: %s" % err]

    audit = audit_check(history, curated_summary, question_reviews, aar_flags, transcript_issue_count)

    sidecar = {
        "reviewed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "history": os.path.basename(history_path),
        "scenario_title": title,
        "curated_summary": curated_summary,
        "question_reviews": question_reviews,
        "audit": audit,
    }

    out_path = os.path.splitext(history_path)[0] + ".reviewed.json"
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sidecar, f, indent=2, ensure_ascii=False)
    os.replace(tmp, out_path)
    print("[transcript_review] wrote %s" % out_path)

    proofreader.close()
    return sidecar


def main():
    ap = argparse.ArgumentParser(description="Agentic transcript review for AAR preparation")
    ap.add_argument("history", nargs="?", help="path to a history JSON file")
    ap.add_argument("--summary", action="store_true", help="print curated summary only")
    ap.add_argument("--audit", action="store_true", help="print audit checklist only")
    args = ap.parse_args()

    if not args.history:
        print("usage: python transcript_review.py <history.json>", file=sys.stderr)
        return 2

    if not os.path.isfile(args.history):
        print("not found: %s" % args.history, file=sys.stderr)
        return 2

    sidecar_path = os.path.splitext(args.history)[0] + ".reviewed.json"
    if os.path.isfile(sidecar_path):
        with open(sidecar_path, encoding="utf-8") as f:
            sidecar = json.load(f)
    else:
        sidecar = run_review(args.history)

    if args.summary:
        print(json.dumps(sidecar.get("curated_summary"), indent=2, ensure_ascii=False))
    elif args.audit:
        print(json.dumps(sidecar.get("audit"), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(sidecar, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
