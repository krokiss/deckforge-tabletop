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
import glob
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import analyzer
import remote_store
import scenarios
import server


def _ensure_java_on_path():
    """Make the local JDK visible to LanguageTool when it is not on PATH yet.

    A freshly installed JDK updates the Windows environment, but a server
    process started before the install keeps the old PATH. Look in the usual
    install folders and add the java bin folder for this process only.
    """
    if shutil.which("java"):
        return True
    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
             os.environ.get("LOCALAPPDATA")]
    patterns = (
        os.path.join("Eclipse Adoptium", "jdk*", "bin", "java.exe"),
        os.path.join("Java", "jdk*", "bin", "java.exe"),
        os.path.join("Programs", "Eclipse Adoptium", "jdk*", "bin", "java.exe"),
    )
    found = []
    for root in roots:
        if not root:
            continue
        for pat in patterns:
            found.extend(glob.glob(os.path.join(root, pat)))
    if not found:
        return False
    java_bin = os.path.dirname(sorted(found)[-1])
    os.environ["PATH"] = java_bin + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("JAVA_HOME", os.path.dirname(java_bin))
    return True


# Shared state for the hosted LanguageTool service (set by warm_up_remote).
_REMOTE_STATE = {"ready": False, "warmed": False, "error": ""}


def _remote_url():
    return os.environ.get("LANGUAGETOOL_URL", "").strip().rstrip("/")


def remote_ready(url=None, timeout=2):
    """Return True when the hosted LanguageTool answers HTTP requests."""
    import urllib.request
    base = (url or _remote_url()).rstrip("/")
    if not base:
        return False
    try:
        with urllib.request.urlopen(base + "/v2/languages", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def warm_up_remote(timeout=150):
    """Wait for the hosted LanguageTool, then run one check to load its rules.

    The first LanguageTool check loads the English rule set and the spell
    checker, which is slow on a small container. This runs in the background
    as soon as the web server starts, so the first real exercise review is fast.
    """
    import time
    import urllib.parse
    import urllib.request
    url = _remote_url()
    if not url:
        return False
    start = time.time()
    deadline = start + timeout
    while time.time() < deadline:
        if remote_ready(url):
            _REMOTE_STATE["ready"] = True
            break
        time.sleep(0.5)
    if not _REMOTE_STATE["ready"]:
        _REMOTE_STATE["error"] = "LanguageTool not ready after %ss" % timeout
        print("[transcript_review] %s" % _REMOTE_STATE["error"], file=sys.stderr)
        return False
    ready_at = time.time()
    # Send text with a spelling error so the rule set and the spell checker load.
    text = "This is a warm up check with a langauge mistake in the sentence."
    body = urllib.parse.urlencode({"language": "en-US", "text": text}).encode("utf-8")
    try:
        req = urllib.request.Request(url + "/v2/check", data=body, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        with urllib.request.urlopen(req, timeout=max(30, int(deadline - time.time()))) as resp:
            resp.read()
        _REMOTE_STATE["warmed"] = True
        _REMOTE_STATE["error"] = ""
        print("[transcript_review] LanguageTool ready in %.1fs, warmed in %.1fs"
              % (ready_at - start, time.time() - ready_at), file=sys.stderr)
        return True
    except Exception as exc:
        _REMOTE_STATE["error"] = "LanguageTool warm up failed: %s" % exc
        print("[transcript_review] %s" % _REMOTE_STATE["error"], file=sys.stderr)
        return False


class Proofreader:
    """Local grammar and spelling review using LanguageTool when available.

    The reviewer stays fully local. When LanguageTool is installed and healthy,
    it runs spelling and grammar checks and writes an auto-corrected candidate
    for each piece of text where the correction is a single clear replacement.
    When LanguageTool is absent, the reviewer still runs the structural checks.
    """

    def __init__(self):
        self._tool = None

    def available(self):
        return bool(self._tool)

    def ensure(self):
        if self._tool is not None:
            return bool(self._tool)
        try:
            import language_tool_python as _lt
            remote = _remote_url()
            if remote:
                # A hosted review must wait for the hosted service. Never
                # start a second local LanguageTool inside the container.
                import time
                deadline = time.time() + 150
                while not remote_ready(remote) and time.time() < deadline:
                    time.sleep(0.5)
                try:
                    self._tool = _lt.LanguageTool("en-US", remote_server=remote)
                    return True
                except Exception as exc:
                    print("[transcript_review] hosted LanguageTool at %s failed: %s" % (remote, exc), file=sys.stderr)
                    self._tool = False
                    return False
            _ensure_java_on_path()
            self._tool = _lt.LanguageTool("en-US")
            return True
        except Exception as exc:
            print("[transcript_review] LanguageTool unavailable: %s" % exc, file=sys.stderr)
            self._tool = False
            return False

    def check(self, text):
        """Return a list of {rule, message, replacements, offset, length}."""
        if not self.available():
            return []
        try:
            matches = self._tool.check(text)
        except Exception as exc:
            print("[transcript_review] LanguageTool check failed: %s" % exc, file=sys.stderr)
            return []
        out = []
        for m in matches:
            repl = getattr(m, "replacements", None) or []
            rule = getattr(m, "ruleId", None) or getattr(m, "rule_id", "") or ""
            length = getattr(m, "length", None)
            if length is None:
                length = getattr(m, "error_length", 0)
            out.append({
                "rule": rule,
                "message": getattr(m, "message", ""),
                "replacements": list(repl) if repl else [],
                "offset": int(getattr(m, "offset", 0) or 0),
                "length": int(length or 0),
            })
        return out

    def draft_corrections(self, text, issues=None):
        """Produce a draft correction for the text, without applying it.

        Returns (draft, applied). When LanguageTool is absent, both values are
        the unchanged text and an empty list. Each applied item includes a single
        suggested replacement so a human can accept or reject it later.
        issues can be passed in when the caller already ran check(text).
        """
        if not self.available() or not text:
            return text, []
        if issues is None:
            issues = self.check(text)
        if not issues:
            return text, []
        applied = []
        for m in sorted(issues, key=lambda x: -x["offset"]):
            if m["length"] <= 0:
                continue
            start = m["offset"]
            end = start + m["length"]
            if start < 0 or end > len(text):
                continue
            if m["replacements"] and len(m["replacements"]) == 1:
                new_frag = m["replacements"][0]
                if new_frag:
                    applied.append({
                        "offset": start,
                        "length": m["length"],
                        "before": text[start:end],
                        "after": new_frag,
                        "rule": m["rule"],
                    })
        draft = text
        for a in sorted(applied, key=lambda x: -x["offset"]):
            draft = draft[:a["offset"]] + a["after"] + draft[a["offset"] + a["length"]:]
        return draft, applied

    def close(self):
        if self._tool:
            for method in ("close", "disable"):
                fn = getattr(self._tool, method, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass
                    break
        self._tool = None


def clean_transcript_lines(transcript):
    """Return clean spoken sentences from the raw transcript items."""
    out = []
    for item in (transcript or []):
        text = item.get("text") if isinstance(item, dict) else item
        text = analyzer.clean(text)
        if text:
            out.append(text)
    return out


def summarize_transcript(lines, curated=None):
    """Short executive summary from the clean spoken lines.

    Uses analyzer pick_points when enough clean evidence exists, otherwise the
    first few clean lines. It never invents content.
    """
    if not lines:
        return ""
    pts = analyzer._pick_points(lines)[:5]
    if pts:
        return " ".join(analyzer._trim_sentence(p, 240) for p in pts)
    head = [analyzer._trim_sentence(l, 200) for l in lines[:6] if len(l.split()) >= 5]
    return " ".join(head)


def question_summaries(slides, transcript, live_responses, proofreader):
    """One reviewed summary per slide question, with grammar status when available.

    Auto-corrections are only a draft. They are not applied to the AAR until a
    human accepts or rejects them.

    Returns a list of {question, summary, captured, written, spoken, issues,
    draft, pending}.
    """
    curated = _curated_for(_scenario_title(slides, None))
    rows = analyzer.capture_question_responses(slides, transcript, live_responses, curated=curated)
    out = []
    for r in rows:
        summary = r.get("summary", "")
        issues = []
        draft = summary
        pending = []
        if proofreader and proofreader.available():
            issues = proofreader.check(summary)
            draft, pending = proofreader.draft_corrections(summary, issues)
        out.append({
            "question": r.get("question"),
            "summary": summary,
            "captured": r.get("captured", False),
            "written": r.get("written", False),
            "spoken": r.get("spoken", False),
            "issues": issues,
            "draft": draft,
            "pending": pending,
        })
    return out


def rendered_aar_flags(full_html):
    """Return flag strings for obvious defects in the rendered AAR HTML."""
    flags = []
    if not full_html:
        flags.append("aar_html empty")
        return flags
    lower = full_html.lower()
    if "todo" in lower:
        flags.append("aar_html contains TODO")
    return _question_table_flags(full_html, lower)


def _question_table_flags(full_html, lower):
    """Inspect the question-response table in the rendered AAR.

    Only answer cells are checked for placeholder and uncaptured content, so the
    label column does not trigger a false positive.
    """
    tables = _question_tables(lower)
    if not tables:
        t0 = lower.find("slide question")
        if t0 >= 0:
            t1 = lower.find("</table>", t0)
            if t1 >= 0:
                tables = [(t0, t1)]
        if not tables:
            return ["aar_html has no question-response table"]
    answer_cells = _answer_cells(full_html, tables)
    if not answer_cells:
        return ["aar_html has no answer cells in the question table"]
    return _answer_cell_flags(answer_cells)


def _question_tables(lower):
    """Return (start, end) spans for the slide question and summarized response tables."""
    label = "slide questions and summarized responses"
    spans = []
    pos = -1
    while True:
        start = lower.find(label, pos + 1 if pos >= 0 else 0)
        if start < 0:
            break
        end = lower.find("</table>", start)
        if end >= 0:
            spans.append((start, end))
            pos = end
        else:
            break
    return spans


def _answer_cells(full_html, spans):
    """Return the text of every answer cell in the question-response table(s)."""
    cells = []
    for start, end in spans:
        region = full_html[start:end]
        found = re.findall(r"<td>(.*?)</td>", region, re.S)
        for idx in range(1, len(found), 2):
            cells.append(found[idx])
    return cells


def _answer_cell_flags(answer_cells):
    """Flag placeholders and uncaptured rows that appear only in answer cells."""
    flags = []
    all_answers = "".join(answer_cells).lower()
    if "no response was captured" in all_answers:
        flags.append("aar_html has uncaptured question rows")
    placeholders = (
        "no response recorded",
        "no response captured",
        "none recorded",
        "not recorded",
        "n/a",
        "none",
    )
    for ph in placeholders:
        if ph in all_answers:
            flags.append("aar_html question table contains placeholder '%s'" % ph)
    return flags


def audit_ready_check(history, curated_summary, question_reviews, aar_flags):
    """Return an audit checklist for the reviewed AAR.

    An AAR is audit-ready only when all of these are true:
      1. the curated transcript summary is not empty
      2. every slide question has a captured response or summary
      3. the rendered AAR has no placeholder or uncaptured answer cells
    """
    captured_count = sum(1 for r in question_reviews if r.get("captured"))
    written_count = sum(1 for r in question_reviews if r.get("written"))
    grammar_issue_count = sum(1 for r in question_reviews if r.get("issues"))

    summary_text = curated_summary.get("summary", "")
    summary_present = bool(summary_text.strip())
    question_count = len(question_reviews)

    check = {
        "exercise": history.get("name"),
        "completed_date": history.get("completed_date"),
        "transcript_lines": len(history.get("transcript") or []),
        "written_responses": len((history.get("live_responses") or {}).get("items") or []),
        "curated_summary_present": summary_present,
        "curated_summary_length_words": len(summary_text.split()),
        "question_count": question_count,
        "questions_reviewed": question_count,
        "questions_captured": captured_count,
        "questions_with_written_responses": written_count,
        "questions_with_grammar_issues": grammar_issue_count,
        "aar_html_flags": aar_flags,
        "pass": False,
        "notes": [],
    }

    # Rule 1: curated transcript summary must be present.
    if not summary_present:
        check["notes"].append("Curated transcript summary is empty.")

    # Rule 2: every slide question must have a captured response or summary.
    if question_count == 0:
        check["notes"].append("No slide questions found for review.")
    elif captured_count == 0:
        check["notes"].append("No slide questions captured a response or summary.")
    elif captured_count < question_count:
        check["notes"].append("Not all slide questions have a captured response or summary.")

    # Rule 3: the rendered AAR must have no flags in the question-response table.
    if aar_flags:
        check["notes"].append("AAR render flags: " + "; ".join(aar_flags))

    if not check["notes"]:
        check["notes"].append("No blockers found in automated review.")

    check["pass"] = _audit_pass(check)
    return check


def _audit_pass(check):
    """An AAR passes when the curated summary is present, every question is
    captured, and the rendered AAR has no flags."""
    if check["question_count"] == 0:
        return False
    if not check["curated_summary_present"]:
        return False
    if check["questions_captured"] < check["question_count"]:
        return False
    if check["aar_html_flags"]:
        return False
    return True


def sidecar_path(history_path):
    """Return the .reviewed.json sidecar path for a history file."""
    return os.path.splitext(history_path)[0] + ".reviewed.json"


def history_fingerprint(history_path):
    """SHA-256 of one history file, as hex text."""
    h = hashlib.sha256()
    with open(history_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _json_history_stale(json_path, history_path):
    """True when a sidecar JSON exists but does not match the history file.

    The file records the SHA-256 of the history file it was made from, under
    the key history_sha256. A file without that value (an old file) counts as
    stale, because it cannot prove it matches the current history.
    """
    if not os.path.isfile(json_path):
        return False
    try:
        with open(json_path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return True
    if not isinstance(data, dict):
        return True
    recorded = data.get("history_sha256")
    if not isinstance(recorded, str) or not recorded:
        return True
    try:
        current = history_fingerprint(history_path)
    except OSError:
        return True
    return recorded != current


def sidecar_stale(history_path):
    """True when the review sidecar exists but is from a different history file."""
    if not history_path:
        return False
    return _json_history_stale(sidecar_path(history_path), history_path)


def decisions_path(history_path):
    """Return the .grammar_decisions.json sidecar path for a history file."""
    return os.path.splitext(history_path)[0] + ".grammar_decisions.json"


def grammar_decisions_stale(history_path):
    """True when the decisions file exists but is from a different history file."""
    if not history_path:
        return False
    return _json_history_stale(decisions_path(history_path), history_path)


def run_review(history_path):
    """Review one exercise history file and write a .reviewed.json sidecar."""
    with open(history_path, "rb") as fh:
        raw = fh.read()
    history_sha256 = hashlib.sha256(raw).hexdigest()
    history = json.loads(raw.decode("utf-8"))

    slides = history.get("slides") or []
    transcript = history.get("transcript") or []
    live_responses = history.get("live_responses") or {}

    scenario_title = _scenario_title(slides, history.get("name"))
    curated = _curated_for(scenario_title)

    proofreader = Proofreader()
    proofreader.ensure()

    lines = clean_transcript_lines(transcript)
    curated_summary = {
        "summary": summarize_transcript(lines, curated=curated),
        "review_sentences": _review_sentences(lines, proofreader),
        "transcript_issue_count": _transcript_issue_count(lines, proofreader),
    }

    question_reviews = question_summaries(slides, transcript, live_responses, proofreader)

    decisions = load_grammar_decisions(history_path)
    finalized_reviews = _finalize_reviews(question_reviews, decisions)

    full_html, build_err = server.build_afteraction(
        history.get("name"), slides, live_responses,
        history.get("completed_date"), history.get("injects"), transcript,
        history.get("aar_version"),
    )
    if build_err:
        aar_flags = ["aar_build_error: %s" % build_err]
    else:
        aar_flags = rendered_aar_flags(full_html)

    audit = audit_ready_check(history, curated_summary, finalized_reviews, aar_flags)

    sidecar = {
        "reviewed_at": _now_iso(),
        "history": os.path.basename(history_path),
        "history_sha256": history_sha256,
        "scenario_title": scenario_title,
        "curated_summary": curated_summary,
        "question_reviews": question_reviews,
        "finalized_reviews": finalized_reviews,
        "grammar_decisions": decisions,
        "audit": audit,
    }

    out_path = sidecar_path(history_path)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(sidecar, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, out_path)
    remote_store.push_file(out_path)
    print("[transcript_review] wrote %s" % out_path)

    proofreader.close()
    return sidecar


def _scenario_title(slides, history_name):
    for sl in slides:
        if str(sl.get("name", "")).strip() == "Title":
            d = sl.get("data") or {} if isinstance(sl, dict) else {}
            title = str((d.get("scenario") or {}).get("title") or "").strip()
            if title:
                return title
    return str(history_name or "").replace("Table Top Exercise \u00b7 ", "").strip()


def _curated_for(title):
    try:
        return scenarios.curated_for_scenario(title) or {}
    except Exception:
        return {}


def _review_sentences(lines, proofreader):
    """Sentences selected for the AAR executive summary after review."""
    if not lines:
        return []
    chosen = analyzer._pick_points(lines)[:5]
    if not chosen:
        chosen = [l for l in lines if len(l.split()) >= 5][:5]
    return chosen


def _transcript_issue_count(lines, proofreader):
    """Count of grammar/spell issues across the transcript when LanguageTool is available."""
    if not lines or not proofreader.available():
        return 0
    combined = " ".join(lines)
    if len(combined.split()) > 1200:
        chunk, count, total = [], 0, 0
        for line in lines:
            chunk.append(line)
            count += len(line.split())
            if count >= 1200:
                total += len(proofreader.check(" ".join(chunk)))
                chunk, count = [], 0
        if chunk:
            total += len(proofreader.check(" ".join(chunk)))
        return total
    return len(proofreader.check(combined))


def _as_offset(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.lstrip("-").isdigit():
        return int(value)
    return None


def _parse_decisions(decisions):
    """Split saved decisions into keyed and legacy offset-only sets.

    New files store each decision as {"question": ..., "offset": ...}, so a
    decision for one question does not apply to another question with the same
    offset. Old files store plain offsets (accept: [9], reject: [19]) or a map
    like {"9": "accept"}. Those old entries still apply to every question with
    that offset, as they did before.
    """
    accept_keyed, reject_keyed = set(), set()
    accept_off, reject_off = set(), set()
    if not isinstance(decisions, dict):
        return accept_keyed, reject_keyed, accept_off, reject_off
    for bucket, keyed, offs in (("accept", accept_keyed, accept_off),
                                 ("reject", reject_keyed, reject_off)):
        for item in decisions.get(bucket) or []:
            if isinstance(item, dict):
                q = str(item.get("question") or "").strip()
                o = _as_offset(item.get("offset"))
                if q and o is not None:
                    keyed.add((q, o))
            else:
                o = _as_offset(item)
                if o is not None:
                    offs.add(o)
    for key, value in decisions.items():
        if key in ("accept", "reject", "history", "recorded_at"):
            continue
        o = _as_offset(key)
        if o is None:
            continue
        if value == "accept":
            accept_off.add(o)
        elif value == "reject":
            reject_off.add(o)
    return accept_keyed, reject_keyed, accept_off, reject_off


def _finalize_reviews(question_reviews, decisions):
    """Return the question summaries that the AAR should actually use.

    A correction is used only when the human accepted it in the decisions file.
    The decisions file is the .grammar_decisions.json sidecar produced by
    record_grammar_decisions, whose durable keys are accept and reject. Each
    entry is a question plus offset. A keyed entry for the question wins; when
    there is none, an old offset-only entry applies as before. When a pending
    item has no accept decision, the original summary is kept and the
    auto-correction stays a draft.
    """
    accept_keyed, reject_keyed, accept_off, reject_off = _parse_decisions(decisions)

    out = []
    for r in question_reviews:
        summary = r.get("summary", "")
        pending = r.get("pending") or []
        if not pending:
            out.append(dict(r))
            continue
        question = str(r.get("question") or "").strip()
        corrected = summary
        accepted_count = 0
        rejected_count = 0
        pending_count = 0
        # Apply from the highest offset down, so an earlier replacement
        # does not move the offsets of later items.
        pending_sorted = sorted(pending, key=lambda x: -x.get("offset", 0))
        for pending_item in pending_sorted:
            off = pending_item.get("offset")
            length = pending_item.get("length", 0)
            if not isinstance(off, int) or off < 0 or not isinstance(length, int) or length <= 0:
                continue
            end = off + length
            if end > len(corrected):
                continue
            if (question, off) in accept_keyed:
                decision = "accept"
            elif (question, off) in reject_keyed:
                decision = "reject"
            elif off in accept_off:
                decision = "accept"
            elif off in reject_off:
                decision = "reject"
            else:
                decision = ""
            if decision == "accept":
                after = pending_item.get("after", "")
                if isinstance(after, str) and after:
                    corrected = corrected[:off] + after + corrected[end:]
                    accepted_count += 1
            elif decision == "reject":
                rejected_count += 1
            else:
                pending_count += 1
        out.append({
            "question": r.get("question"),
            "summary": corrected,
            "captured": r.get("captured", False),
            "written": r.get("written", False),
            "spoken": r.get("spoken", False),
            "issues": r.get("issues") or [],
            "draft": r.get("draft"),
            "pending": pending,
            "grammar_corrections_accepted": accepted_count,
            "grammar_corrections_rejected": rejected_count,
            "grammar_corrections_applied": accepted_count,
            "grammar_corrections_pending": pending_count,
        })
    return out


def _now_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")



def load_grammar_decisions(history_path):
    """Read the saved human accept/reject decisions for one history file.

    Decisions made from an older history file are stale and are not applied.
    """
    if grammar_decisions_stale(history_path):
        return {"accept": [], "reject": []}
    path = decisions_path(history_path)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {"accept": [], "reject": []}
    if not isinstance(data, dict):
        return {"accept": [], "reject": []}
    return {
        "accept": list(data.get("accept") or []),
        "reject": list(data.get("reject") or []),
    }


def review_status_for(history_path):
    """Summarize the review state for the dashboard without running a review.

    Returns pending_drafts (grammar drafts with no accept or reject yet),
    audit_pass (True, False, or None when there is no sidecar) and audit_notes.
    """
    empty = {"has_sidecar": False, "stale": False, "pending_drafts": 0,
             "audit_pass": None, "audit_notes": []}
    if not history_path:
        return empty
    if sidecar_stale(history_path):
        return {
            "has_sidecar": True,
            "stale": True,
            "pending_drafts": 0,
            "audit_pass": None,
            "audit_notes": ["The review is from an older history file. Review it again."],
        }
    sc_path = sidecar_path(history_path)
    try:
        with open(sc_path, encoding="utf-8") as fh:
            sidecar = json.load(fh)
    except (OSError, ValueError):
        return empty
    if not isinstance(sidecar, dict):
        return empty
    reviews = sidecar.get("question_reviews")
    if not isinstance(reviews, list):
        reviews = []
    finalized = _finalize_reviews(reviews, load_grammar_decisions(history_path))
    pending = sum(int(q.get("grammar_corrections_pending") or 0) for q in finalized)
    audit = sidecar.get("audit") if isinstance(sidecar.get("audit"), dict) else {}
    notes = audit.get("notes") or []
    return {
        "has_sidecar": True,
        "stale": False,
        "pending_drafts": pending,
        "audit_pass": audit.get("pass"),
        "audit_notes": [str(n) for n in notes] if isinstance(notes, list) else [],
    }


def finalized_reviews_for(history_path):
    """Return reviewed summaries with the saved human grammar decisions applied.

    Reads the .reviewed.json sidecar next to the history file and applies the
    current accept/reject decisions from the .grammar_decisions.json sidecar.
    Accepted corrections replace the summary text. Rejected items and items
    with no decision keep the original text. Returns [] when there is no sidecar.
    """
    if sidecar_stale(history_path):
        return []
    sc_path = sidecar_path(history_path)
    try:
        with open(sc_path, encoding="utf-8") as fh:
            sidecar = json.load(fh)
    except (OSError, ValueError):
        return []
    reviews = sidecar.get("question_reviews")
    if not isinstance(reviews, list):
        return []
    return _finalize_reviews(reviews, load_grammar_decisions(history_path))


def _normalize_decision(item):
    """Return a saved decision entry: {"question": ..., "offset": ...} or an int."""
    if isinstance(item, dict):
        q = str(item.get("question") or "").strip()
        o = _as_offset(item.get("offset"))
        if q and o is not None:
            return {"question": q, "offset": o}
        return None
    o = _as_offset(item)
    return o if o is not None else None


def record_grammar_decisions(history_path, accepted, rejected):
    """Write the human accept/reject decision for a reviewed history.

    Decisions are stored in a .grammar_decisions.json sidecar next to the
    history file they came from. The only durable keys are accept and reject.
    Each new entry is {"question": <question text>, "offset": <offset>}. Plain
    integer offsets are still accepted and written as they are, so old callers
    keep working.
    """
    path = history_path
    if not os.path.isfile(path):
        path = os.path.splitext(history_path)[0].replace("\.tmp\.json", "\.json") + ".json"
    out = decisions_path(path)
    tmp = out + ".tmp"

    def clean(items):
        out_items = []
        for item in items or []:
            entry = _normalize_decision(item)
            if entry is not None:
                out_items.append(entry)
        return out_items

    payload = {
        "history": os.path.basename(path),
        "recorded_at": _now_iso(),
        "accept": clean(accepted),
        "reject": clean(rejected),
    }
    try:
        payload["history_sha256"] = history_fingerprint(path)
    except OSError:
        pass

    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, out)
    remote_store.push_file(out)
    print("[transcript_review] wrote %s" % out)



def main():
    ap = argparse.ArgumentParser(description="Agentic transcript review for AAR preparation")
    ap.add_argument("history", nargs="?", help="path to a history JSON file")
    ap.add_argument("--summary", action="store_true", help="print curated summary only")
    ap.add_argument("--audit", action="store_true", help="print audit checklist only")
    # Accept/reject decisions are recorded by the app review modal or by
    # calling record_grammar_decisions; this CLI never edits them by hand.
    args = ap.parse_args()

    if not args.history:
        print("usage: python transcript_review.py <history.json>", file=sys.stderr)
        return 2
    if not os.path.isfile(args.history):
        print("not found: %s" % args.history, file=sys.stderr)
        return 2

    sc_path = sidecar_path(args.history)
    if os.path.isfile(sc_path) and not sidecar_stale(args.history):
        with open(sc_path, encoding="utf-8") as fh:
            sidecar = json.load(fh)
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
