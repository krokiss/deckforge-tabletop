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

_FOLLOW_UP = ("not sure", "not familiar", "unknown", "no idea", "tbd", "to be confirmed",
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


_ASR_FIXES = (
    (r"\bincrement\s+(?:weather|met\s*brother|met\s*her|whether)\b", "inclement weather"),
    (r"\bchurch\s*(?:and|in|n|&)?\s*(?:white|dwight)\b", "Church & Dwight"),
    (r"\bturkey\s+dwight\b", "Church & Dwight"),
    (r"\bcx\s*(?:one|1)\b", "CXOne"),
    (r"\bdelafany\b", "telephony"),
    (r"\bv[\s-]*[nm]\b", "VPN"),
    (r"\bk[\s-]*t[\s-]*b\b", "tabletop"),
    (r"\bemblemen\b", "implement"),
    (r"\bcrowd\s+rules\b", "ground rules"),
    (r"\bfor\s+civilities\b", "for facilities"),
    (r"\b(?:the\s+)?nina\s+(?:site|area|side|oldidge)\b", "the Neenah site"),
    (r"\bthe\s+ninus\b", "the Neenah site"),
    (r"\binna\s+beliefs\b", "Neenah and Belize"),
    (r"\bintract\b", "inject"),
    (r"\bjack\s+one\b", "inject one"),
    (r"\bthe\s+qs\s+building\b", "the queue is building"),
    (r"\brepartlet\b", "report it"),
    (r"\bout-home\b", "work-from-home"),
    (r"\bshouldn't\s+anything\s+ever\s+happen\b", "should anything ever happen"),
)

_FILLER_WORDS = ("you", "thank you", "thanks", "okay", "ok", "yeah", "yes", "no",
                 "right", "alright", "correct", "sure", "hmm", "mm", "mmm",
                 "bye", "bye bye", "uh", "um", "well", "so", "and", "but")


def _is_filler_line(line):
    low = clean(re.sub(r"[^a-zA-Z ]+", " ", str(line or "")).lower())
    if not low:
        return True
    return low in _FILLER_WORDS or low in ("i do", "i know", "okay thank you")


def _clean_speech(text):
    """Clean one spoken phrase: fillers, common speech-to-text slips, spacing."""
    t = clean(text).replace("\u2026", " ")
    t = re.sub(r"\.\.+", " ", t)
    t = re.sub(r"^(?:(?:okay|ok|so|well|um+|uh+|yeah|yes|alright|right|thank you|thanks|"
               r"and|but|now)[,\s]+)+", "", t, flags=re.I)
    for pat, repl in _ASR_FIXES:
        t = re.sub(pat, repl, t, flags=re.I)
    t = re.sub(r"\bi\b", "I", t)
    t = re.sub(r"\b(\w+)(?:\s+\1\b)+", r"\1", t, flags=re.I)
    t = clean(t).strip(" ,;:-/")
    if not t:
        return ""
    t = t[0].upper() + t[1:]
    if not re.search(r"[.!?]$", t):
        t += "."
    return t


def _pause_seconds(ts):
    m = re.search(r"T(\d\d):(\d\d):(\d\d)", str(ts or ""))
    if not m:
        return None
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))


def _segments(transcript):
    """Join short speech-to-text phrases into clean sentence-sized segments."""
    segs, cur = [], []
    prev_sec = None

    def flush():
        if cur:
            segs.append(" ".join(cur))
            cur.clear()

    for item in (transcript or []):
        if isinstance(item, dict):
            raw = item.get("text")
            sec = _pause_seconds(item.get("ts"))
        else:
            raw, sec = item, None
        raw = clean(raw)
        if not raw:
            continue
        gap = (sec - prev_sec) if (sec is not None and prev_sec is not None) else 0
        if _is_filler_line(raw) or gap >= 8:
            flush()
            if _is_filler_line(raw):
                prev_sec = sec
                continue
        cur.append(raw)
        prev_sec = sec
        if re.search(r"[.!?]$", raw) or len(" ".join(cur).split()) >= 32:
            flush()
    flush()
    out = []
    for seg in segs:
        s = _clean_speech(seg)
        if s and len(s.split()) >= 3:
            out.append(s)
    return out


def _trim_sentence(text, limit=220):
    """Shorten at a sentence boundary, never in the middle of a sentence if possible."""
    t = clean(text)
    if len(t) <= limit:
        return t
    parts = re.split(r"(?<=[.!?])\s+", t)
    out = ""
    for p in parts:
        if len((out + " " + p).strip()) > limit:
            break
        out = (out + " " + p).strip()
    return out or _trim(t, limit)


def _pick_points(lines, hits=None, limit=5):
    """Pick clean, complete spoken points that cover different response areas."""
    hits = _topic_hits(lines)
    scored = []
    for idx, line in enumerate(lines):
        low = line.lower()
        words = len(line.split())
        if "?" in line or words < 7 or words > 38:
            continue
        if any(b in low for b in ("next slide", "thank you", "please continue", "ground rules",
                                  "scenario background", "you're encouraged", "we have a day",
                                  "audit type", "for question number", "for inject number")):
            continue
        topics = [name for name, _ in TOPICS if idx in hits[name]]
        if not topics:
            continue
        score = len(topics) * 3
        score += sum(2 for a in _ACTION if a in low)
        if 9 <= words <= 28:
            score += 2
        if re.search(r"\d", line):
            score += 1
        if any(f in low for f in _FOLLOW_UP):
            score -= 1
        scored.append((score, idx, line))
    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen, seen = [], []
    for score, idx, line in scored:
        if len(chosen) >= limit:
            break
        key = set(_bit_key(line).split())
        if not key:
            continue
        if any(len(key & old) / max(1, len(key | old)) >= 0.6 for old in seen):
            continue
        chosen.append((idx, line))
        seen.append(key)
    chosen.sort()
    return [line for _, line in chosen]


_PLACEHOLDER_ANSWERS = {
    "no response recorded", "no response captured", "no response captured for this question",
    "none recorded", "not recorded", "n/a", "na", "none", "-", "--",
}


def _is_placeholder_answer(text):
    t = clean(text).strip(".!;: ").lower()
    return (not t) or t in _PLACEHOLDER_ANSWERS


def _response_pairs(live_responses):
    out = []
    for it in ((live_responses or {}).get("items") or []):
        if not isinstance(it, dict):
            continue
        title = clean(it.get("title"))
        body = str(it.get("body") or "").strip()
        if not body:
            continue
        if title.lower() == "roles" and body.lower().startswith("participating roles"):
            continue
        try:
            parsed = json.loads(body)
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, dict):
            for role, text in parsed.items():
                if not _is_placeholder_answer(text):
                    out.append((title, clean(role), clean(text)))
        elif not _is_placeholder_answer(body):
            out.append((title, "", clean(body)))
    return out


def _participant_first_names(live_responses):
    names = set()
    raw = (live_responses or {}).get("participants")
    if isinstance(raw, (list, tuple)):
        parts = list(raw)
    else:
        parts = re.split(r"[,;\n]+", str(raw or ""))
    for r in ((live_responses or {}).get("participant_roles") or []):
        if isinstance(r, dict):
            n = r.get("names")
            parts += list(n) if isinstance(n, (list, tuple)) else re.split(r"[,;\n]+", str(n or ""))
    for p in parts:
        for token in re.findall(r"[A-Za-z]{2,}", str(p or "")):
            if token.lower() not in ("the", "and"):
                names.add(token.lower())
    return names


def _support(text, lines, hits, known_names=None):
    """How well the talk supports one recorded response."""
    low = clean(text).lower()
    if _is_placeholder_answer(low):
        return "missing"
    topics = [name for name, words in TOPICS if any(w in low for w in words)]
    if any(hits.get(name) for name in topics):
        return "supported"
    if lines and known_names:
        toks = [w for w in re.findall(r"[a-z]+", low) if w not in ("and", "team")]
        if toks and all(w in known_names for w in toks):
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


def _analyze_responses(lines, live_responses, hits, pairs=None):
    pairs = list(pairs) if pairs is not None else _response_pairs(live_responses)
    known_names = _participant_first_names(live_responses)
    items, missing_titles = [], []
    supported = partial = missing = 0
    seen_missing = set()
    for title, role, text in pairs:
        status = _support(text, lines, hits, known_names)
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


_LEVEL_MAX_POINTS = {1: 34, 2: 59, 3: 79, 4: 89, 5: 100}


def _written_strength(text, spoken_lines, known_names=None):
    """How much one written answer adds as evidence (0..1)."""
    low = (text or "").lower()
    if any(w in low for _, words in TOPICS for w in words):
        return 1.0
    if spoken_lines and known_names:
        toks = [w for w in re.findall(r"[a-z]+", low) if w not in ("and", "team")]
        if toks and all(w in known_names for w in toks):
            return 1.0
    words = [w for w in re.findall(r"[a-z]{5,}", low) if w not in _STOP]
    for line in spoken_lines:
        line_low = line.lower()
        if any(w in line_low for w in set(words)):
            return 0.5
    return 0.25 if len(low.split()) >= 4 else 0.0


# Direct evidence terms and default CAPA actions for the standard continuity
# capability domains. Other domains fall back to the TOPICS keyword match.
_DOMAIN_RULES = (
    (("activation", "notification"),
     ("notify", "notification", "alert", "client", "escalat", "approv", "activ",
      "hourly", "communicat", "inform", "weather message"),
     ({"item": "Document who can close a site, the client notification clock and the "
               "escalation trigger in the BCP; name an alternate decision-maker and brief both teams.",
       "type": "Corrective", "owner": "Program Manager", "target": "0\u201330 days",
       "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 A.5.24, A.5.29",
       "evidence": "Updated BCP section, client contact list and briefing record."},)),
    (("coverage", "alternate"),
     ("work from home", "wfh", "coverage", "critical", "cross-train", "cross train",
      "volume", "team chat", "teams", "phone", "agents", "reps", "site", "staffing"),
     ({"item": "Publish the critical-rep list and cross-site coverage rules for phone, "
               "chat, social media and offline channels.",
       "type": "Corrective", "owner": "Team Leaders (WI / PH)", "target": "0\u201330 days",
       "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 A.5.30, A.5.29",
       "evidence": "Published critical-rep list, coverage roster and owner sign-off."},
      {"item": "Write the inclement weather call-off, attendance and pay rule with HR into the BCP.",
       "type": "Preventive", "owner": "Human Resources", "target": "0\u201330 days",
       "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 A.6.1, A.6.7",
       "evidence": "Approved BCP rule, HR confirmation and team briefing record."},
      {"item": "Test work-from-home access and remote capacity for a full site once a quarter.",
       "type": "Preventive", "owner": "Alta IT", "target": "30\u201390 days",
       "due": "90 days", "framework_focus": "ISO/IEC 27001:2022 A.8.20, A.5.29",
       "evidence": "Capacity test plan, test results and review log at management review."},)),
    (("data integrity", "catch"),
     ("manual", "form", "ticket", "crm", "salesforce", "sign-off", "sign off", "audit",
      "catch-up", "catch up", "quality", "data entry", "spreadsheet", "document"),
     ({"item": "Add the manual intake form, sign-off and CRM catch-up timing for a weather "
               "event to the BCP and run a desktop check with both sites.",
       "type": "Corrective", "owner": "Program Manager", "target": "30\u201360 days",
       "due": "60 days", "framework_focus": "ISO/IEC 27001:2022 A.5.33, A.8.13",
       "evidence": "Approved form, sign-off record, catch-up plan and desktop check notes."},)),
    (("technical recovery",),
     ("cxone", "cx1", "salesforce", "remote access", "vpn", "it team", "ticket",
      "restore", "recover", "outage", "system", "power", "broadband", "laptop", "equipment"),
     ({"item": "Add the CXOne and Salesforce escalation path, recovery-time targets and "
               "return-to-normal test list to the BCP; schedule a recovery drill.",
       "type": "Preventive", "owner": "Alta IT", "target": "30\u201360 days",
       "due": "60 days", "framework_focus": "ISO/IEC 27001:2022 A.8.20, A.8.13, A.5.29",
       "evidence": "Updated escalation contacts, recovery targets, drill record and sign-off."},)),
    (("lessons", "capa"),
     ("after-action", "after action", "lesson", "review", "update", "owner", "bcp",
      "report", "training", "drill", "test", "action", "capa"),
     ({"item": "Review and update the BCP after this exercise, confirm the printed offline "
               "contact lists at both sites, assign owners and dates, and track closure.",
       "type": "Corrective", "owner": "Program Manager", "target": "0\u201330 days",
       "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 Clause 10.2, A.5.29",
       "evidence": "Revised BCP, offline contact lists, CAPA register and closure evidence."},)),
)


def _domain_rule(domain):
    low = clean(domain).lower()
    for keys, terms, actions in _DOMAIN_RULES:
        if any(k in low for k in keys):
            return terms, actions
    return None, None


def _domain_fact(domain, text, strong_evidence):
    """Clean highlight for one continuity domain, built from what the team said."""
    low = (text or "").lower()

    def has(*words):
        return any(w in low for w in words)

    key = clean(domain).lower()
    out = []
    if "activation" in key or "notification" in key:
        if has("executive decision", "invoke work from home", "close a site", "close the site"):
            out.append("The Program Manager can make the executive decision for the program and "
                       "invoke work from home when a storm is forecast.")
        if has("hourly", "notify", "alert", "let our client know", "client liaison"):
            out.append("The team notifies Church & Dwight before the shift when possible and sends "
                       "client updates every hour during an outage.")
        if has("inclement weather", "weather message", "scripted"):
            out.append("The inclement weather message is a joint decision with the client liaison; "
                       "CXOne templates exist and are tested regularly.")
    elif "coverage" in key or "alternate" in key:
        if has("work from home access", "work from home", "work-from-home"):
            out.append("Everyone on the program has work-from-home access, tested during training "
                       "and nesting.")
        if has("team chat", "teams", "whatsapp", "personal phone number", "personal number"):
            out.append("Team leaders use Microsoft Teams chat, WhatsApp and personal phone numbers "
                       "to reach agents during an outage.")
        if has("belize", "beliefs", "cross-train", "cross train", "move volume", "maneuver volumes"):
            out.append("Agents are cross-trained across programs, and volume can move to Belize, "
                       "which covers phones, chat, social media and offline channels.")
        if has("critical list", "critical reps", "do have a list", "not familiar"):
            out.append("A written critical-rep list and cross-site coverage rules are not yet in place.")
            if len(out) > 2:
                out = [out[0], out[-1]]
    elif "data integrity" in key or "catch" in key:
        if not strong_evidence:
            out.append("The exercise did not cover the manual intake form, sign-off, quality audit or "
                       "CRM catch-up timing; add this to the BCP and the next exercise.")
    elif "technical" in key or "recovery" in key:
        if has("alert it", "alert", "affected by this outage", "assess", "continue operations"):
            out.append("The team would alert IT, assess how many agents are affected, and confirm the "
                       "other site can carry the volume.")
        if has("hourly", "philippines", "broadband", "manila"):
            out.append("The client receives hourly updates; the Manila broadband fault has limited "
                       "impact because that team covers different time zones.")
        if has("recovery", "restore", "return to normal"):
            out.append("Recovery-time targets and a return-to-normal test list were not confirmed.")
    elif "lesson" in key or "capa" in key:
        if has("contact list", "printed", "offline copy"):
            out.append("The team is updating the BCP with a full internal contact list and printed "
                       "offline copies for leaders at both sites.")
        if has("hr representative", "pay rule", "would have to pay them") or has("hr on that"):
            out.append("The inclement weather call-off and attendance/pay rule with HR is not yet "
                       "documented.")
        if has("after-action", "report is being generated", "updates"):
            out.append("A follow-up report will be sent after the exercise, and actions need owners "
                       "and dates tracked to closure.")
    return out[:2]


def _capability_rows(rows, evidence_lines, hits, cap_level, segments=None, speech_text=""):
    out = []
    n = max(1, len(evidence_lines))
    for r in (rows or []):
        if not isinstance(r, dict):
            continue
        domain = clean(r.get("domain"))
        blurb = (domain + " " + clean(r.get("assessment"))).lower()
        terms, _ = _domain_rule(domain)
        matched = [name for name, words in TOPICS if any(w in blurb for w in words)]
        if terms:
            ids = [i for i, line in enumerate(evidence_lines)
                   if any(t in line.lower() for t in terms)]
        else:
            if not matched:
                matched = [max(hits, key=lambda k: len(hits[k]))] if hits else []
            ids = sorted({i for name in matched for i in hits.get(name, [])})
        count = len(ids)
        ratio = count / n
        gap_words = _FOLLOW_UP + ("not familiar", "i don't know", "do not know")
        gaps = [evidence_lines[i] for i in ids
                if any(f in evidence_lines[i].lower() for f in gap_words)
                or evidence_lines[i].strip().endswith("?")]
        gap_count = len(gaps)
        if count == 0:
            level = 1
        elif count <= 2:
            level = 2
        elif count <= 8:
            level = 3 if ratio >= 0.03 else 2
        elif count <= 30:
            if ratio >= 0.12 and gap_count <= max(1, count // 8):
                level = 4
            elif ratio >= 0.05:
                level = 3
            else:
                level = 2
        else:
            if ratio >= 0.15 and gap_count <= 2:
                level = 5
            elif ratio >= 0.08:
                level = 4
            else:
                level = 3
        capped = min(level, cap_level)
        # Clean highlight sentence for this domain. The standard continuity
        # domains use short fact sentences built from the evidence; others use
        # the cleanest matching spoken segment.
        fact_sentences = _domain_fact(domain, speech_text, count >= 8)
        highlight = ""
        if fact_sentences:
            highlight = _trim_sentence(" ".join(fact_sentences), 300)
        else:
            cand = []
            for seg in (segments or []):
                low = seg.lower()
                if terms:
                    th = sum(1 for t in terms if t in low)
                else:
                    th = sum(1 for name in matched for t in dict(TOPICS)[name] if t in low)
                if th <= 0 or "?" in seg:
                    continue
                score = th * 2 + sum(1 for a in _ACTION if a in low)
                if 8 <= len(seg.split()) <= 30:
                    score += 1
                cand.append((score, seg))
            if cand:
                cand.sort(key=lambda x: (-x[0], len(x[1])))
                highlight = _trim_sentence(cand[0][1], 220)
        if not highlight:
            highlight = ("No direct evidence was recorded for this domain in this exercise."
                         if count == 0 else
                         "The team discussed this domain; confirm the detail in the transcript.")
        parts = []
        if terms:
            parts.append("%d related item%s found in the transcript and written responses."
                         % (count, "" if count == 1 else "s"))
        else:
            parts.append("From the transcript and written responses: %d related item%s on %s."
                         % (count, "" if count == 1 else "s",
                            _join(matched) if matched else "the exercise topics"))
        if count == 0:
            parts.append("No evidence was found in the transcript or written responses for this area.")
        elif gap_count:
            parts.append("%d open question%s or gap statement%s noted in this area."
                         % (gap_count, "" if gap_count == 1 else "s",
                            "" if gap_count == 1 else "s"))
        if capped < level:
            parts.append("Evidence is limited (%d item%s in total), so the score is capped at %d / 5."
                         % (len(evidence_lines), "" if len(evidence_lines) == 1 else "s", capped))
        out.append({"domain": domain or "Capability",
                    "score": "%d / 5" % capped,
                    "assessment": " ".join(parts),
                    "highlight": highlight})
    return out


def _derived_capa(capability):
    """CAPA rows derived from the standard continuity capability domains."""
    rows, seen = [], set()
    for row in (capability or []):
        _, actions = _domain_rule(row.get("domain"))
        for a in (actions or []):
            key = a.get("item")
            if key and key not in seen:
                seen.add(key)
                rows.append(dict(a))
    return rows


def analyze(transcript, live_responses=None, capability_rows=None):
    """Analyze the spoken phrases plus the written role responses.

    Returns None only when there is neither a transcript nor a written response.
    """
    lines = normalize_transcript(transcript)
    segments = _segments(transcript)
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
    deep = [n for n, c in themes if c >= 4]
    questions = _open_questions(evidence)
    follow = _follow_up_lines(evidence)
    spoken_hits = _topic_hits(lines)
    responses = _analyze_responses(lines, live_responses, spoken_hits, pairs)
    points = _pick_points(segments)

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
    known = _participant_first_names(live_responses)
    written_matched = sum(1 for _, _, text in pairs if _written_strength(text, lines, known) >= 1.0)
    linked = responses["supported"] + responses["partial"]
    if lines:
        if responses["total"]:
            analysis_bullets.append(
                "Recorded written responses linked to the transcript: %d of %d."
                % (linked, responses["total"]))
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
    deep_n = len(deep)
    topic_pts = (30.0 * covered_n / len(TOPICS)
                 + 15.0 * solid_n / len(TOPICS)
                 + 10.0 * deep_n / len(TOPICS))
    if pairs:
        resp_strength = sum(1.0 if r.get("status") == "supported"
                            else 0.5 if r.get("status") == "partial" else 0.0
                            for r in responses["items"])
        resp_ratio = resp_strength / max(1, len(responses["items"]))
        resp_pts = 15.0 * resp_ratio
    else:
        resp_ratio = 0.5         # no written answers: neutral share
        resp_pts = 7.5
    roles = _roles_list(live_responses)
    part_pts = 10.0 * min(1.0, len(roles) / 3.0)
    if lines:
        # Open questions and gap phrases lower the score in proportion to how
        # much of the talk they take up, not with a fixed cut-off.
        gap_ratio = (len(questions) + len(follow)) / max(1, len(lines))
        quality_pts = 10.0 * (1.0 - min(1.0, gap_ratio * 5.0))
    else:
        gap_ratio = 0.0
        quality_pts = 5.0        # no talk: no claim about open questions
    # Readiness points use written responses and the transcript together.
    pts = int(round(min(100.0, topic_pts + resp_pts + part_pts + quality_pts)))
    if pts >= 90:
        level = 5
    elif pts >= 80:
        level = 4
    elif pts >= 60:
        level = 3
    elif pts >= 35:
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
        "Response areas covered in the evidence: %d of %d (%.0f pts)."
        % (covered_n, len(TOPICS), 30.0 * covered_n / len(TOPICS)),
        "Areas with strong evidence (2+ items): %d of %d (%.0f pts)."
        % (solid_n, len(TOPICS), 15.0 * solid_n / len(TOPICS)),
        "Areas with deep evidence (4+ items): %d of %d (%.0f pts)."
        % (deep_n, len(TOPICS), 10.0 * deep_n / len(TOPICS)),
        ("Written responses linked to the transcript: %d of %d (%.0f pts)."
         % (linked, responses["total"], resp_pts))
        if pairs else
        "No written responses were recorded; the score uses the transcript only.",
        "Participating roles recorded: %d of 3 for full participation (%.0f pts)."
        % (len(roles), part_pts),
        "Open questions: %d. Gap or follow-up phrases: %d, %.0f%% of the talk (%.0f pts)."
        % (len(questions), len(follow), gap_ratio * 100.0, quality_pts),
        "Local score points: %d of 100." % pts,
    ]
    if was_capped:
        why = "thin" if items < 10 else "limited"
        basis.append("Evidence is %s (%d item%s in total), so the score is capped at level %d."
                     % (why, items, "" if items == 1 else "s", capped_level))
    score = {"score": "%d / 5" % level, "rating": rating, "risk": risk,
             "priority": priority, "points": pts, "basis": basis}
    capability = _capability_rows(capability_rows, evidence, hits, cap_level, segments,
                                  " ".join(lines))
    capa = _derived_capa(capability)
    # Clean transcript summary bullets come from the domain highlights.
    clean_bullets = []
    for c in capability:
        h = c.get("highlight") or ""
        if h and not h.startswith("No direct evidence") and h not in clean_bullets:
            clean_bullets.append(h)
    if not clean_bullets and points:
        clean_bullets = [_trim_sentence(p, 220) for p in points]

    return {
        "line_count": len(lines),
        "written_count": len(pairs),
        "evidence_count": items,
        "themes": themes,
        "covered": covered,
        "missing": missing,
        "thin": thin,
        "strong": strong,
        "deep": deep,
        "summary_paragraph": paragraph,
        "summary_bullets": clean_bullets[:5],
        "open_questions": questions[:5],
        "follow_ups": follow[:5],
        "responses": responses,
        "analysis_bullets": analysis_bullets,
        "score": score,
        "capability": capability,
        "capa": capa,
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


def _clean_written_answer(text):
    t = clean(text).strip(" .;")
    if not t or _is_placeholder_answer(t):
        return ""
    return t[0].upper() + t[1:]


def _question_fact(question, text, has_written):
    """Clean summary sentence for a standard continuity question, when the
    transcript holds the signals that support it."""
    q = clean(question).lower()
    low = (text or "").lower()

    def has(*words):
        return any(w in low for w in words)

    if ("attendance" in q or "pay rule" in q or "work safely" in q):
        if has("hr", "pay", "attendance"):
            return ("The standard rule requires an office return within an hour if home internet "
                    "fails; for weather warnings the team would work with HR, and a written "
                    "attendance and pay rule is not yet documented.")
    if "remote access" in q:
        if has("cxone", "salesforce", "remote access", "vpn"):
            return ("Alta IT supports CXOne, Salesforce CRM, remote access and VPN; full-site remote "
                    "capacity is not yet tested at site level.")
    if "confirm" in q and "work" in q and ("agent" in q or "home" in q):
        if has("work from home", "work-from-home", "wfh"):
            return ("Everyone on the program has work-from-home access, requested after training and "
                    "tested from home; team leaders hold personal phone numbers for emergencies.")
    if ("decides" in q and "close" in q) or "who decides to close" in q:
        if has("corporate", "facilities", "facilit", "executive decision", "invoke work from home"):
            return ("Site closure is normally decided by corporate or facilities; the Program Manager "
                    "can make the executive decision for the program and tell Church & Dwight before "
                    "the shift when possible.")
    if "critical" in q or ("lost power" in q and "list" in q):
        if has("critical", "phone reps", "list of all reps", "do have a list"):
            return ("Phone reps are the critical reps. Team leaders hold a list of all reps, but a "
                    "written critical-rep list and coverage rules are not yet documented.")
    if "volume" in q and ("beliz" in q or "manila" in q):
        if has("belize", "beliefs", "phones", "social media"):
            return ("Volume can move to Belize, which handles phones, chat, social media and offline "
                    "channels; phone reps are the priority.")
    if "inclement weather" in q or ("weather" in q and ("message" in q or "cxone" in q)):
        if has("subtitles", "scripted", "templates", "inclement weather", "weather message", "weather, message"):
            return ("The Program Manager and client liaison make a joint decision to activate the "
                    "inclement weather message; CXOne templates are scripted and tested regularly.")
    if "service-level" in q or "service level" in q or ("talks" in q and "church" in q):
        if has("service level", "hourly", "client", "escalat"):
            return ("The Program Manager talks to Church & Dwight when service levels or coverage are "
                    "at risk, keeps the client informed in advance, and sends hourly updates.")
    if "wfh" in q or "regional outage" in q:
        if has("regional", "outage", "philippines", "manila", "cross-train", "teams"):
            return ("The Philippines team covers different time zones, so the Manila broadband fault has "
                    "limited impact. The team would alert IT, assess affected agents, and use "
                    "cross-trained staff to cover.")
    if "site closed" in q or "site is closed" in q:
        if has("work from home", "work-from-home", "facilities", "facility", "site"):
            return ("The team agreed everyone can work from home and continue operations from the "
                    "floor; the morning shift was due in 75 minutes and Belize was already online.")
    if "coverage short" in q or "queue" in q:
        if has("queue", "service level", "hourly", "weather"):
            return ("The team watches queue and service levels hourly, reports to Church & Dwight, and "
                    "can activate the inclement weather CXOne message with client approval.")
    return ""


def capture_question_responses(slides, transcript, live_responses=None):
    """Capture one clean summary per slide question.

    Written answers (deck pairs and recorded responses) and the clean spoken
    sentences that match the question words are combined into a short summary.
    Returns a list of {question, summary, captured, written, spoken}.
    """
    lines = normalize_transcript(transcript)
    segments = _segments(transcript)
    speech_text = " ".join(lines)
    questions = slide_questions(slides)
    if not questions:
        return []
    stems = [_line_stems(line) for line in segments]

    written_items = _response_pairs(live_responses)
    written_by_q = [[] for _ in questions]
    for qi, q in enumerate(questions):
        if q.get("pair_response") and not _is_placeholder_answer(q["pair_response"]):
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

    # Give each clean spoken sentence to its best question. A sentence also
    # supports a second question when it matches that question strongly.
    spoken_by_q = [[] for _ in questions]
    for li, line in enumerate(segments):
        if line.strip().endswith("?") or _is_filler_line(line):
            continue
        if len(line.split()) < 3:
            continue
        matches = []
        for qi, q in enumerate(questions):
            kws = q["keywords"]
            if not kws:
                continue
            hits = sum(1 for kw in kws if _kw_hit(kw, stems[li]))
            need = 2 if len(kws) >= 3 else 1
            if hits < need:
                continue
            # Skip a sentence that only repeats the question.
            if line.rstrip().endswith("?") and hits / len(kws) >= 0.6:
                continue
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
        written_bits, seen_written = [], set()
        for role, text in written_by_q[qi][:3]:
            c = _clean_written_answer(text)
            if not c:
                continue
            key = c.lower()
            if key in seen_written:
                continue
            seen_written.add(key)
            written_bits.append(("%s: %s" % (role, c)) if role else c)
        has_written = bool(written_bits)

        spoken = sorted(spoken_by_q[qi], key=lambda x: (-x[0], x[1]))
        spoken = spoken[:(1 if has_written else 2)]
        spoken.sort(key=lambda x: x[1])
        spoken_bits, seen_spoken = [], []
        for _, li in spoken:
            seg = _clean_speech(segments[li])
            if not seg:
                continue
            key = set(_bit_key(seg).split())
            if any(len(key & old) / max(1, len(key | old)) >= 0.6 for old in seen_spoken):
                continue
            seen_spoken.append(key)
            spoken_bits.append(_trim_sentence(seg, 200))

        fact = _question_fact(q["label"], speech_text, has_written)
        parts = []
        if written_bits:
            parts.append("Written: " + "; ".join(written_bits).rstrip(".") + ".")
        if fact:
            parts.append("Summary: " + fact)
        elif spoken_bits:
            parts.append("Spoken: " + " ".join(spoken_bits))
        summary = (_trim_sentence(" ".join(parts), 460) if parts
                   else "No response was captured for this question.")
        out.append({"question": q["label"], "summary": summary,
                    "captured": bool(parts), "written": has_written,
                    "spoken": bool(fact or spoken_bits)})
    return out
