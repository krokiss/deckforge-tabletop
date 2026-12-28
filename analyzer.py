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


def _evidence_item_count(spoken, pairs):
    return len(spoken) + len(pairs)


def _thin_cap(items):
    """Highest score level allowed when few evidence items exist."""
    if items < 2:
        return 2
    if items < 6:
        return 3
    if items < 10:
        return 4
    return 5


def _dedupe_pairs(pairs):
    """Drop repeated written answers (same text on several slides)."""
    out, seen = [], set()
    for title, role, text in pairs:
        key = clean(text).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append((title, role, text))
    return out


_LEVEL_MAX_POINTS = {1: 27, 2: 49, 3: 71, 4: 89, 5: 100}


def _written_strength(text, spoken_lines):
    """How much one written answer adds as evidence (0..1)."""
    low = (text or "").lower()
    if any(w in low for _, words in TOPICS for w in words):
        return 1.0
    words = [w for w in re.findall(r"[a-z]{5,}", low) if w not in _STOP]
    for line in spoken_lines:
        line_low = line.lower()
        if any(w in line_low for w in set(words)):
            return 0.5
    return 0.25 if len(low.split()) >= 4 else 0.0


def _capability_rows(rows, evidence_lines, hits, cap_level):
    out = []
    n = max(1, len(evidence_lines))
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
        elif count == 1:
            level = 2
        elif count == 2:
            level = 3
        elif count <= 4:
            level = 4 if (n >= 6 and ratio >= 0.2) else 3
        else:
            level = 5 if (n >= 8 and ratio >= 0.3) else 4
        capped = min(level, cap_level)
        parts = ["From the transcript and written responses: %d related item%s on %s."
                 % (count, "" if count == 1 else "s",
                    _join(matched) if matched else "the exercise topics")]
        if count == 0:
            parts.append("No evidence was found in the transcript or written responses for this area.")
        else:
            gaps = [evidence_lines[i] for i in ids
                    if any(f in evidence_lines[i].lower() for f in _FOLLOW_UP)
                    or evidence_lines[i].strip().endswith("?")]
            if gaps:
                parts.append("Open or gap points in this area: %d." % len(gaps))
        if capped < level:
            parts.append("Evidence is limited (%d item%s in total), so the score is capped at %d / 5."
                         % (len(evidence_lines), "" if len(evidence_lines) == 1 else "s", capped))
        out.append({"domain": domain or "Capability",
                    "score": "%d / 5" % capped,
                    "assessment": " ".join(parts)})
    return out


def analyze(transcript, live_responses=None, capability_rows=None):
    """Analyze the spoken phrases plus the written role responses.

    Returns None only when there is neither a transcript nor a written response.
    """
    lines = normalize_transcript(transcript)
    all_pairs = _response_pairs(live_responses)
    pairs = _dedupe_pairs(all_pairs)
    if not lines and not pairs:
        return None

    evidence = lines + [text for _, _, text in pairs]
    items = len(evidence)
    cap_level = _thin_cap(items)
    if not pairs:
        # Without written role responses the evidence cannot reach the top level.
        cap_level = min(cap_level, 4)
    hits = _topic_hits(evidence)
    themes = sorted(((n, len(ids)) for n, ids in hits.items()),
                    key=lambda kv: (-kv[1], kv[0]))
    covered = [n for n, c in themes if c > 0]
    missing = [n for n, c in themes if c == 0]
    thin = [n for n, c in themes if c == 1]
    strong = [n for n, c in themes if c >= 2]
    questions = _open_questions(evidence)
    follow = _follow_up_lines(evidence)
    spoken_hits = _topic_hits(lines)
    responses = _analyze_responses(lines, live_responses, spoken_hits)
    points = _pick_points(evidence, hits)

    # -- executive summary ---------------------------------------------------
    if lines and pairs:
        bits = ["The exercise evidence holds %d spoken phrase%s and %d written response%s."
                % (len(lines), "" if len(lines) == 1 else "s",
                   len(pairs), "" if len(pairs) == 1 else "s")]
    elif lines:
        bits = ["The transcription holds %d spoken phrase%s; no written responses were recorded."
                % (len(lines), "" if len(lines) == 1 else "s")]
    else:
        bits = ["No spoken transcript was recorded; the assessment uses %d written response%s."
                % (len(pairs), "" if len(pairs) == 1 else "s")]
    if covered:
        bits.append("The evidence covered %d of %d response areas."
                    % (len(covered), len(TOPICS)))
    else:
        bits.append("The evidence did not match the standard response areas.")
    if strong:
        bits.append("The strongest areas were %s."
                    % _join("%s (%d)" % (n, c) for n, c in themes if c >= 2))
    if missing:
        bits.append("No evidence was found for %s." % _join(missing))
    if questions:
        bits.append("%d open question%s found." % (len(questions),
                                                  "" if len(questions) == 1 else "s"))
    if follow:
        bits.append("%d gap or follow-up phrase%s found."
                    % (len(follow), "" if len(follow) == 1 else "s"))
    paragraph = " ".join(bits)

    # -- analysis of the recorded responses against the talk ----------------
    analysis_bullets = []
    written_matched = sum(1 for _, _, text in pairs if _written_strength(text, lines) >= 1.0)
    if lines:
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
    else:
        analysis_bullets.append(
            "No spoken transcript was recorded; the analysis uses %d written response%s."
            % (len(pairs), "" if len(pairs) == 1 else "s"))
    if pairs:
        analysis_bullets.append(
            "Distinct written responses matching a response area: %d of %d." % (written_matched, len(pairs)))
    if strong:
        analysis_bullets.append("Areas supported by the evidence: %s."
                                % _join("%s (%d)" % (n, c) for n, c in themes if c >= 2))
    if thin:
        analysis_bullets.append("Areas with only one evidence item: %s." % _join(thin))
    if missing:
        analysis_bullets.append("Areas with no evidence: %s." % _join(missing))
    if questions:
        analysis_bullets.append("Open questions found: %d." % len(questions))
    if follow:
        analysis_bullets.append("Gap or follow-up points found: %d." % len(follow))

    # -- readiness score -----------------------------------------------------
    covered_n = len(covered)
    solid_n = len(strong)
    topic_pts = 35.0 * covered_n / len(TOPICS) + 10.0 * solid_n / len(TOPICS)
    if pairs:
        strength = sum(_written_strength(text, lines) for _, _, text in pairs)
        resp_pts = 25.0 * strength / len(pairs)
    else:
        resp_pts = 12.5          # no written answers: neutral share
    roles = _roles_list(live_responses)
    part_pts = 5.0 * min(1.0, len(roles) / 3.0) + (5.0 if pairs else 0.0)
    if lines:
        quality_pts = (10.0 * (1.0 - min(1.0, len(questions) / 6.0))
                       + 10.0 * (1.0 - min(1.0, len(follow) / 6.0)))
    else:
        quality_pts = 10.0       # no talk: no claim about open questions
    # Readiness points use written responses and the transcript together.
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
    raw_level = level
    capped_level = min(level, cap_level)
    was_capped = capped_level < raw_level
    if was_capped:
        pts = min(pts, _LEVEL_MAX_POINTS[capped_level])
        level = capped_level
    rating, risk, priority = _LEVELS[level]
    basis = [
        "Evidence used: %d spoken phrase%s and %d written response%s."
        % (len(lines), "" if len(lines) == 1 else "s",
           len(pairs), "" if len(pairs) == 1 else "s"),
        "Response areas covered in the evidence: %d of %d." % (covered_n, len(TOPICS)),
        (        "Distinct written responses matching a response area: %d of %d."
         % (written_matched, len(pairs)))
        if pairs else
        "No written responses were recorded; the score uses the transcript only.",
        "Open questions found: %d. Gap or follow-up phrases found: %d."
        % (len(questions), len(follow)),
        "Participating roles recorded: %d." % len(roles),
        "Local score points: %d of 100." % pts,
    ]
    if was_capped:
        why = "thin" if items < 10 else "limited"
        basis.append("Evidence is %s (%d item%s in total), so the score is capped at level %d."
                     % (why, items, "" if items == 1 else "s", capped_level))
    score = {"score": "%d / 5" % level, "rating": rating, "risk": risk,
             "priority": priority, "points": pts, "basis": basis}

    return {
        "line_count": len(lines),
        "written_count": len(pairs),
        "evidence_count": items,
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
        "capability": _capability_rows(capability_rows, evidence, hits, cap_level),
    }


# --------------------------------------------------------------------------- #
# Responses captured for the questions on the exercise slides                #
# --------------------------------------------------------------------------- #

_Q_STOP = set("""about after again against all also and any are because been
before being between both but can could did does doing done during each few
for from further had has have having here how into itself just like make makes
may might more most much must need needs now off once only other our ours out
over own same she should some such than that the their theirs them then there
these they this those through too under until very was we were what when where
which while who whom why will with within would you your yours team teams
response responses respond answer answers decision decisions point points
critical""".split())


def _stem(w):
    w = w.lower()
    if len(w) <= 3:
        return w
    for suf in ("ation", "ating", "ments", "ment", "ings", "ing", "ions", "ion",
                "ness", "ity", "ies", "ied", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[:-len(suf)]
            break
    if w.endswith("e") and len(w) > 3:
        w = w[:-1]
    return w


def _keywords(text):
    out = []
    for w in re.findall(r"[a-z][a-z0-9-]{2,}", (text or "").lower()):
        if w in _Q_STOP:
            continue
        st = _stem(w)
        if st and st not in out:
            out.append(st)
    return out


def _line_stems(line):
    toks = re.findall(r"[a-z0-9]+", line.lower())
    return {_stem(t) for t in toks if len(t) >= 2}


def _kw_hit(kw, stems):
    if kw in stems:
        return True
    if len(kw) >= 4:
        for t in stems:
            if len(t) >= 4 and (t.startswith(kw) or kw.startswith(t)):
                return True
    return False


def _overlap(text, keywords):
    stems = _line_stems(text)
    return sum(1 for kw in keywords if _kw_hit(kw, stems))


def _norm_title(text):
    t = clean(text).lower().replace("\u2014", "-").replace("\u2013", "-")
    return re.sub(r"\s+", " ", t)


def _title_matches(item_title, slide_name):
    a, b = _norm_title(item_title), _norm_title(slide_name)
    if not a or not b:
        return False
    if a == b:
        return True
    ma = re.match(r"^(inject\s*#\s*\d+|decision\s+[a-z0-9]+)", a)
    mb = re.match(r"^(inject\s*#\s*\d+|decision\s+[a-z0-9]+)", b)
    if ma and mb:
        return re.sub(r"\s+", "", ma.group(1)) == re.sub(r"\s+", "", mb.group(1))
    return a in b or b in a


def slide_questions(slides):
    """Questions and response points found on the exercise slides."""
    out = []
    for s in (slides or []):
        name = clean(s.get("name"))
        data = s.get("data") if isinstance(s.get("data"), dict) else {}
        if name.startswith("Inject #"):
            title = clean(data.get("title"))
            detail = clean(data.get("detail"))
            prompt = clean(data.get("prompt")) or "Team response"
            if prompt.lower().startswith("team response"):
                prompt = "Team response"
            kws = _keywords(title + " " + detail)
            if not kws:
                kws = _keywords(prompt)
            out.append({"slide": name, "kind": "inject",
                        "label": "%s \u2014 %s" % (name, prompt),
                        "keywords": kws, "pair_response": ""})
        elif name.startswith("Decision"):
            pairs = data.get("pairs") or []
            for i, p in enumerate(pairs):
                if not isinstance(p, dict):
                    continue
                q = clean(p.get("question"))
                if not q:
                    continue
                out.append({"slide": name, "kind": "decision", "qidx": i,
                            "label": "%s \u2014 Q%d. %s" % (name, i + 1, q),
                            "keywords": _keywords(q),
                            "pair_response": clean(p.get("response"))})
    return out


def _condense_text(text, limit=140):
    t = clean(text).strip("-*: ").strip()
    if not t:
        return ""
    for i, ch in enumerate(t):
        if ch in ".!?":
            nxt = t[i + 1] if i + 1 < len(t) else ""
            if not (ch == "." and nxt.isdigit()):
                t = t[:i + 1]
                break
    return _trim(t, limit)


_FILLER_START = ("okay", "ok ", "so ", "well ", "alright", "thanks",
                 "thank you", "good morning", "good afternoon", "good discussion",
                 "let's start", "let us start", "let's begin", "moving on",
                 "next slide", "next inject")


def _is_filler(line):
    low = clean(line).lower()
    if len(low.split()) < 3:
        return True
    return low.startswith(_FILLER_START)


def _bit_key(text):
    return re.sub(r"[^a-z0-9 ]+", "", text.lower()).strip()


def _add_bit(bits, text):
    """Add a condensed sentence, skipping or merging near duplicates."""
    c = _condense_text(text)
    if not c:
        return
    key = _bit_key(c)
    for i, bit in enumerate(bits):
        bkey = _bit_key(bit)
        if key == bkey or key in bkey:
            return
        if bkey in key:
            bits[i] = c
            return
    bits.append(c)


def capture_question_responses(slides, transcript, live_responses=None):
    """Capture one summarized response per slide question.

    Written answers (deck pairs and recorded responses) and spoken phrases that
    match the question words are joined and condensed into a short summary.
    Returns a list of {question, summary, captured, written, spoken}.
    """
    lines = normalize_transcript(transcript)
    questions = slide_questions(slides)
    if not questions:
        return []
    stems = [_line_stems(line) for line in lines]

    written_items = _response_pairs(live_responses)
    written_by_q = [[] for _ in questions]
    for qi, q in enumerate(questions):
        if q.get("pair_response"):
            written_by_q[qi].append(("", q["pair_response"]))
        slide_items = [(role, text) for title, role, text in written_items
                       if _title_matches(title, q["slide"])]
        if q["kind"] == "inject":
            written_by_q[qi].extend(slide_items)
        elif q["keywords"]:
            need = min(2, len(q["keywords"]))
            for role, text in slide_items:
                if _overlap(text, q["keywords"]) >= need:
                    written_by_q[qi].append((role, text))

    # Give each spoken phrase to its best question. A phrase also supports a
    # second question when it matches that question strongly (shared answer).
    spoken_by_q = [[] for _ in questions]
    for li, line in enumerate(lines):
        if line.strip().endswith("?") or _is_filler(line):
            continue
        matches = []
        for qi, q in enumerate(questions):
            kws = q["keywords"]
            if not kws:
                continue
            hits = sum(1 for kw in kws if _kw_hit(kw, stems[li]))
            need = 2 if len(kws) >= 3 else 1
            if hits >= need:
                matches.append((hits, hits / len(kws), qi))
        if not matches:
            continue
        matches.sort(key=lambda m: (-m[0], -m[1], m[2]))
        best_hits, _, best_qi = matches[0]
        spoken_by_q[best_qi].append((best_hits, li))
        for hits, ratio, qi in matches[1:]:
            if hits >= 3 and ratio >= 0.6:
                spoken_by_q[qi].append((hits, li))

    out = []
    for qi, q in enumerate(questions):
        # Written and spoken points share one list, so a spoken point that
        # repeats or extends a written point replaces it instead of doubling.
        bits = []
        for role, text in written_by_q[qi][:3]:
            _add_bit(bits, text)
        has_written = bool(bits)

        spoken = sorted(spoken_by_q[qi], key=lambda x: (-x[0], x[1]))
        spoken = spoken[:(1 if has_written else 2)]
        spoken.sort(key=lambda x: x[1])
        for _, li in spoken:
            _add_bit(bits, lines[li])
        summary = (_trim(" ".join(bits), 320) if bits
                   else "No response was captured for this question.")
        out.append({"question": q["label"], "summary": summary,
                    "captured": bool(bits), "written": has_written,
                    "spoken": bool(spoken)})
    return out
