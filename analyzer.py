"""Local analysis of the exercise transcription (in-browser Whisper text).

The full transcript stays in the separate notetaker notes file. This module
turns the spoken phrases into three things for the After-Action Report:

  - a short executive summary of the transcription,
  - an analysis of the recorded responses against what the team said,
  - a readiness and capability score based on the spoken evidence.

Only simple word matching is used. No external service is called.
"""

import json
import re

# Response areas used for the analysis. Each word is matched as a substring of
# the lower-case phrase, so stems such as "escalat" also match "escalation".
TOPICS = (
    ("Detection and assessment",
     ("detect", "identif", "notice", "alert", "monitor", "anomaly", "suspicious",
      "report", "assess", "impact", "severity", "scope", "triage", "recogni",
      "confirm")),
    ("Containment",
     ("contain", "isolat", "block", "disable", "revoke", "suspend", "quarantine",
      "disconnect", "shut down", "shutdown", "stop the", "cut off", "lock")),
    ("Escalation and communication",
     ("escalat", "notify", "notification", "inform", "communicat", "contact", "call",
      "vendor", "client", "customer", "management", "director", "legal", "update")),
    ("Evidence and investigation",
     ("evidence", "log", "preserve", "investigat", "forensic", "chain of custody",
      "timeline", "audit", "records")),
    ("Recovery and continuity",
     ("recover", "restor", "backup", "failover", "alternate", "workaround", "manual",
      "rebuild", "rto", "rpo", "continuity", "generator", "switch", "fallback",
      "power", "site", "queue", "wfh", "work from home")),
    ("Roles and coordination",
     ("role", "owner", "team", "assign", "responsib", "coordinat", "lead", "manager",
      "decision", "approv", "authorit", "accountab")),
    ("Documentation and follow-up",
     ("document", "ticket", "runbook", "polic", "procedure", "review", "lesson",
      "train", "drill", "follow up", "follow-up", "capa", "action plan", "plan",
      "integrity", "catch-up", "catch up", "quality", "sign-off")),
)

_FOLLOW_UP = ("not sure", "unknown", "no idea", "tbd", "to be confirmed",
              "need to", "needs to", "follow up", "unclear", "cannot", "can't",
              "missing", "not recorded", "gap", "no policy", "not defined",
              "to be defined", "don't know", "do not know")

_ACTION = ("will ", "we need", "need to", "must ", "should ", "decided", "agree",
           "confirm", "contact", "notify", "escalate", "restore", "recover",
           "test", "check", "review", "send", "create", "open a ticket", "report")

_LEVELS = {
    1: ("Not ready", "High", "Take action now"),
    2: ("Early stage", "High", "Take action now"),
    3: ("Partially ready", "Medium", "Improve before the next exercise"),
    4: ("Ready", "Low", "Maintain and test"),
    5: ("Highly ready", "Low", "Maintain and test"),
}


def clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def normalize_transcript(transcript):
    """Return the spoken phrases as a list of clean text lines."""
    lines = []
    for item in (transcript or []):
        if isinstance(item, dict):
            text = item.get("text")
        else:
            text = item
        text = clean(text)
        if text:
            lines.append(text)
    return lines


def _trim(text, limit=180):
    t = clean(text)
    if len(t) <= limit:
        return t
    return t[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "..."


def _join(items):
    items = [str(i) for i in items if str(i)]
    if len(items) <= 1:
        return "".join(items)
    if len(items) == 2:
        return "%s and %s" % (items[0], items[1])
    return "%s and %s" % (", ".join(items[:-1]), items[-1])


def _topic_hits(lines):
    hits = {name: [] for name, _ in TOPICS}
    for idx, line in enumerate(lines):
        low = line.lower()
        for name, words in TOPICS:
            if any(w in low for w in words):
                hits[name].append(idx)
    return hits


def _open_questions(lines):
    return [l for l in lines if "?" in l]


def _follow_up_lines(lines):
    return [l for l in lines if any(f in l.lower() for f in _FOLLOW_UP)]


def _pick_points(lines, hits, limit=4):
    """Pick a few strong spoken points, covering different areas."""
    scored = []
    for idx, line in enumerate(lines):
        if line.strip().endswith("?"):
            continue
        low = line.lower()
        topics = [name for name, _ in TOPICS if idx in hits[name]]
        if not topics:
            continue
        words = len(line.split())
        score = len(topics) * 3
        score += sum(2 for a in _ACTION if a in low)
        if 6 <= words <= 28:
            score += 1
        if any(f in low for f in _FOLLOW_UP):
            score -= 1
        scored.append((score, idx, line))
    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen, used, seen = [], set(), set()
    for score, idx, line in scored:
        if len(chosen) >= limit:
            break
        if idx in used:
            continue
        key = clean(line).lower()
        if key in seen:
            continue
        chosen.append((idx, line))
        used.add(idx)
        seen.add(key)
    chosen.sort()
    return [line for _, line in chosen]


def _response_pairs(live_responses):
    out = []
    for it in ((live_responses or {}).get("items") or []):
        if not isinstance(it, dict):
            continue
        title = clean(it.get("title"))
        body = str(it.get("body") or "").strip()
        if not body:
            continue
        try:
            parsed = json.loads(body)
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, dict):
            for role, text in parsed.items():
                if clean(text):
                    out.append((title, clean(role), clean(text)))
        else:
            out.append((title, "", clean(body)))
    return out


def _support(text, lines, hits):
    """How well the talk supports one recorded response."""
    low = text.lower()
    topics = [name for name, words in TOPICS if any(w in low for w in words)]
    if any(hits.get(name) for name in topics):
        return "supported"
    words = [w for w in re.findall(r"[a-z]{5,}", low) if w not in _STOP]
    for line in lines:
        line_low = line.lower()
        if any(w in line_low for w in set(words)):
            return "partial"
    return "missing"


_STOP = set("""about after again also among another because been before being
between could does doing done down during each every from further have having
here into itself just more most much must only other over same should some
such than that their them then there these they this those through under until
very were what when where which while with would your""".split())


def _roles_list(live_responses):
    raw = str((live_responses or {}).get("roles") or "").strip()
    if not raw or raw.lower().startswith("no roles"):
        return []
    raw = raw.replace("Participating roles:", "")
    return [r.strip() for r in raw.split(",") if r.strip()]


def _analyze_responses(lines, live_responses, hits):
    pairs = _response_pairs(live_responses)
    items, missing_titles = [], []
    supported = partial = missing = 0
    seen_missing = set()
    for title, role, text in pairs:
        status = _support(text, lines, hits)
        if status == "supported":
            supported += 1
        elif status == "partial":
            partial += 1
        else:
            missing += 1
            if title and title not in seen_missing:
                seen_missing.add(title)
                missing_titles.append(title)
        items.append({"title": title, "role": role, "status": status})
    return {"total": len(pairs), "supported": supported, "partial": partial,
            "missing": missing, "missing_titles": missing_titles, "items": items}


def _capability_rows(rows, lines, hits):
    out = []
    n = max(1, len(lines))
    for r in (rows or []):
        if not isinstance(r, dict):
            continue
        domain = clean(r.get("domain"))
        blurb = (domain + " " + clean(r.get("assessment"))).lower()
        matched = [name for name, words in TOPICS if any(w in blurb for w in words)]
        if not matched:
            matched = [max(hits, key=lambda k: len(hits[k]))] if hits else []
        ids = sorted({i for name in matched for i in hits.get(name, [])})
        count = len(ids)
        ratio = count / n
        if count == 0:
            level = 1
        elif ratio >= 0.4 or count >= 8:
            level = 5
        elif ratio >= 0.25 or count >= 5:
            level = 4
        elif ratio >= 0.12 or count >= 2:
            level = 3
        else:
            level = 2
        parts = ["From the transcription: %d related phrase%s on %s."
                 % (count, "" if count == 1 else "s",
                    _join(matched) if matched else "the exercise topics")]
        if count == 0:
            parts.append("No spoken evidence was found for this area.")
        else:
            gaps = [lines[i] for i in ids
                    if any(f in lines[i].lower() for f in _FOLLOW_UP)
                    or lines[i].strip().endswith("?")]
            if gaps:
                parts.append("Open or gap points heard in this area: %d." % len(gaps))
        out.append({"domain": domain or "Capability",
                    "score": "%d / 5" % level,
                    "assessment": " ".join(parts)})
    return out


def analyze(transcript, live_responses=None, capability_rows=None):
    """Analyze the spoken phrases. Returns None when there is no transcript."""
    lines = normalize_transcript(transcript)
    if not lines:
        return None

    hits = _topic_hits(lines)
    themes = sorted(((n, len(ids)) for n, ids in hits.items()),
                    key=lambda kv: (-kv[1], kv[0]))
    covered = [n for n, c in themes if c > 0]
    missing = [n for n, c in themes if c == 0]
    thin = [n for n, c in themes if c == 1]
    strong = [n for n, c in themes if c >= 2]
    questions = _open_questions(lines)
    follow = _follow_up_lines(lines)
    responses = _analyze_responses(lines, live_responses, hits)
    points = _pick_points(lines, hits)

    # -- executive summary ---------------------------------------------------
    bits = ["The transcription holds %d spoken phrase%s."
            % (len(lines), "" if len(lines) == 1 else "s")]
    if covered:
        bits.append("The talk covered %d of %d response areas."
                    % (len(covered), len(TOPICS)))
    else:
        bits.append("The talk did not match the standard response areas.")
    if strong:
        bits.append("The strongest areas were %s."
                    % _join("%s (%d)" % (n, c) for n, c in themes if c >= 2))
    if missing:
        bits.append("No spoken evidence was found for %s." % _join(missing))
    if questions:
        bits.append("%d open question%s heard." % (len(questions),
                                                  "" if len(questions) == 1 else "s"))
    if follow:
        bits.append("%d gap or follow-up phrase%s heard."
                    % (len(follow), "" if len(follow) == 1 else "s"))
    paragraph = " ".join(bits)

    # -- analysis of the recorded responses against the talk ----------------
    analysis_bullets = []
    if responses["total"]:
        analysis_bullets.append(
            "Recorded responses linked to the talk: %d of %d."
            % (responses["supported"], responses["total"]))
        if responses["missing_titles"]:
            analysis_bullets.append(
                "Recorded responses with no matching talk found: %s."
                % _join(responses["missing_titles"][:5]))
    else:
        analysis_bullets.append("No written responses were recorded; the analysis uses the talk only.")
    if strong:
        analysis_bullets.append("Areas supported by the talk: %s."
                                % _join("%s (%d)" % (n, c) for n, c in themes if c >= 2))
    if thin:
        analysis_bullets.append("Areas with only one spoken phrase: %s." % _join(thin))
    if missing:
        analysis_bullets.append("Areas with no spoken evidence: %s." % _join(missing))
    if questions:
        analysis_bullets.append("Open questions heard: %d." % len(questions))
    if follow:
        analysis_bullets.append("Gap or follow-up points heard: %d." % len(follow))

    # -- readiness score -----------------------------------------------------
    covered_n = len(covered)
    solid_n = len(strong)
    topic_pts = 35.0 * covered_n / len(TOPICS) + 10.0 * solid_n / len(TOPICS)
    if responses["total"]:
        resp_pts = 25.0 * responses["supported"] / responses["total"]
    else:
        resp_pts = 12.5          # no written answers: neutral share
    roles = _roles_list(live_responses)
    part_pts = 5.0 * min(1.0, len(roles) / 3.0) + (5.0 if responses["total"] else 0.0)
    quality_pts = (10.0 * (1.0 - min(1.0, len(questions) / 6.0))
                   + 10.0 * (1.0 - min(1.0, len(follow) / 6.0)))
    pts = int(round(min(100.0, topic_pts + resp_pts + part_pts + quality_pts)))
    if pts >= 90:
        level = 5
    elif pts >= 72:
        level = 4
    elif pts >= 50:
        level = 3
    elif pts >= 28:
        level = 2
    else:
        level = 1
    rating, risk, priority = _LEVELS[level]
    basis = [
        "Response areas covered in the talk: %d of %d." % (covered_n, len(TOPICS)),
        ("Recorded responses linked to the talk: %d of %d."
         % (responses["supported"], responses["total"]))
        if responses["total"] else
        "No written responses were recorded; the score uses the talk only.",
        "Open questions heard: %d. Gap or follow-up phrases heard: %d."
        % (len(questions), len(follow)),
        "Participating roles recorded: %d." % len(roles),
        "Local score points: %d of 100." % pts,
    ]
    score = {"score": "%d / 5" % level, "rating": rating, "risk": risk,
             "priority": priority, "points": pts, "basis": basis}

    return {
        "line_count": len(lines),
        "themes": themes,
        "covered": covered,
        "missing": missing,
        "thin": thin,
        "strong": strong,
        "summary_paragraph": paragraph,
        "summary_bullets": [_trim(p, 180) for p in points],
        "open_questions": questions[:5],
        "follow_ups": follow[:5],
        "responses": responses,
        "analysis_bullets": analysis_bullets,
        "score": score,
        "capability": _capability_rows(capability_rows, lines, hits),
    }
