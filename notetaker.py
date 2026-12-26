"""Background exercise notetaker.

The notetaker sits idle. It launches only when an exercise starts (the app
calls POST /api/notetaker/start when Present opens). While the exercise runs,
one background thread writes every response the team records - the roles
selected, each inject response per role, each decision answer per question and
role, and each spoken phrase that the browser transcribes with the local
in-browser Whisper model - into a local markdown notes file:

    data/notes/<YYYY-MM-DD>-<exercise-slug>.md

The notes are rewritten after every capture, so they survive a crash. When the
presentation closes (or the exercise is saved to history) the notetaker writes
a closing summary: coverage of the injects and decisions, the roles that were
heard from, the open questions and follow-up candidates it found in the text.

Nothing leaves this machine: data/notes/ is gitignored, like data/history/, and
sync.py backup copies it to the backup path. No external service is called.
"""

import os
import queue
import re
import threading
import time
import unicodedata

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DECKFORGE_DATA") or os.path.join(ROOT, "data")
NOTES_DIR = os.path.join(DATA_DIR, "notes")

# Close a session that receives no capture for this long (an abandoned tab).
IDLE_FINISH_SECONDS = 4 * 3600
# Hard cap on one session, whatever happens.
MAX_SESSION_SECONDS = 12 * 3600

_FOLLOW_UP_WORDS = ("not sure", "unknown", "no idea", "tbd", "to be confirmed",
                    "need to", "needs to", "follow up", "unclear", "cannot",
                    "can't", "missing", "not recorded", "gap", "no policy",
                    "not defined", "to be defined")


def slug(text):
    s = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:70] or "exercise"


def _now_str(ts=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts or time.time()))


def _unique_path(date_str, sl):
    base = "%s-%s" % (date_str, sl)
    path = os.path.join(NOTES_DIR, base + ".md")
    n = 2
    while os.path.exists(path):
        path = os.path.join(NOTES_DIR, "%s-%d.md" % (base, n))
        n += 1
    return path


def _write(path, text):
    """Write LF text, making the notes folder first."""
    os.makedirs(NOTES_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def _lines_with(text, needles):
    out = []
    for line in str(text or "").splitlines():
        low = line.lower()
        if any(n in low for n in needles):
            out.append(line.strip())
    return out


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


class Notetaker:
    """Runs one capture thread for the life of the process; it does nothing
    until a 'start' command arrives."""

    def __init__(self, notes_dir=None):
        self._dir = notes_dir or NOTES_DIR
        self._q = queue.Queue()
        self._lock = threading.Lock()
        self._state = {"running": False}
        self._thread = None

    # -- public API (called from HTTP handlers) -----------------------------

    def start(self, deck_id, name, slides=None):
        """Launch the background thread (first call) and start a session."""
        self._ensure_thread()
        self._q.put({"cmd": "start", "deck_id": deck_id or "", "name": name or "Exercise",
                     "slides": slides or []})
        return self._snapshot()

    def capture(self, event, deck_id=None):
        """Record one saved response. Ignored while no exercise is running."""
        self._q.put({"cmd": "capture", "event": event or {}, "deck_id": deck_id})
        return self._snapshot()

    def stop(self, reason="closed", deck_id=None):
        self._q.put({"cmd": "stop", "reason": reason, "deck_id": deck_id})
        return self._snapshot()

    def status(self):
        return self._snapshot()

    def export_notes(self, deck_id=None):
        """Return (filename, markdown) for the current or last notes file."""
        sess = self._session()
        with self._lock:
            path = (sess or {}).get("path") or self._state.get("path")
        if not path:
            return None
        if sess and deck_id and sess.get("deck_id") and deck_id != sess.get("deck_id"):
            return None
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                return os.path.basename(path), text
            except OSError:
                return None
        if sess:
            text = self._render(sess, sess.get("end_reason") or "closed",
                                final=bool(sess.get("ended_ts")))
            return os.path.basename(path), text
        return None

    # -- internals ----------------------------------------------------------

    def _snapshot(self):
        with self._lock:
            return dict(self._state)

    def _ensure_thread(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="deckforge-notetaker",
                                            daemon=True)
            self._thread.start()

    def _run(self):
        while True:
            try:
                cmd = self._q.get(timeout=20)
            except queue.Empty:
                self._watchdog()
                continue
            try:
                kind = cmd.get("cmd")
                if kind == "start":
                    self._begin(cmd)
                elif kind == "capture":
                    self._record(cmd)
                elif kind == "stop":
                    self._finish(cmd.get("reason") or "closed", cmd.get("deck_id"))
            except Exception as exc:  # never kill the notetaker thread
                with self._lock:
                    self._state = dict(self._state, last_error=str(exc))

    def _watchdog(self):
        sess = self._session()
        if not sess:
            return
        now = time.time()
        if now - sess["last_event"] > IDLE_FINISH_SECONDS:
            self._finish("idle timeout")
        elif now - sess["started_ts"] > MAX_SESSION_SECONDS:
            self._finish("time limit")

    def _session(self):
        with self._lock:
            return self._state.get("session")

    def _begin(self, cmd):
        if self._session():
            self._finish("replaced by a new exercise")
        now = time.time()
        name = _clean(cmd.get("name")) or "Exercise"
        sl = slug(name)
        os.makedirs(self._dir, exist_ok=True)
        path = _unique_path(time.strftime("%Y-%m-%d", time.localtime(now)), sl)
        if self._dir != NOTES_DIR:
            path = os.path.join(self._dir, os.path.basename(path))
        slides = [str((s or {}).get("name") or "") for s in (cmd.get("slides") or [])]
        sess = {
            "id": os.path.splitext(os.path.basename(path))[0],
            "deck_id": cmd.get("deck_id") or "",
            "deck_name": name,
            "path": path,
            "started_ts": now,
            "last_event": now,
            "roles": [],
            "participants": [],
            "participant_roles": [],
            "entries": [],
            "injects": [n for n in slides if n.startswith("Inject #")],
            "decisions": [n for n in slides if n.startswith("Decision ")],
            "discussion": [n for n in slides if n == "Post-Exercise Discussion & Next Steps"],
        }
        _write(path, self._render(sess, None, final=False))
        with self._lock:
            self._state = {"running": True, "session": sess, "started": _now_str(now),
                           "path": path, "captured": 0, "exercise": name}
        # First line of the notes the notetaker wrote, for the log.
        print("[notetaker] started: %s -> %s" % (name, os.path.basename(path)))

    def _record(self, cmd):
        sess = self._session()
        if not sess:
            return                      # nothing was started: capture nothing
        ev = cmd.get("event") or {}
        kind = str(ev.get("kind") or "")
        slide = _clean(ev.get("name"))
        ts = time.time()
        if kind == "roles":
            roles = [str(r) for r in (ev.get("roles") or []) if str(r).strip()]
            people = [str(p) for p in (ev.get("participants") or []) if str(p).strip()]
            proster = []
            for item in (ev.get("participant_roles") or []):
                if not isinstance(item, dict):
                    continue
                role = _clean(item.get("role"))
                if not role:
                    continue
                names = item.get("names") or []
                if isinstance(names, str):
                    names = re.split(r"[,;]+", names)
                cleaned = [_clean(n) for n in names if _clean(n)]
                proster.append({"role": role, "names": cleaned})
            if roles or people or proster:
                sess["roles"] = roles
                sess["participants"] = people
                sess["participant_roles"] = proster
                sess["entries"].append({"ts": ts, "kind": "roles", "roles": roles,
                                        "participants": people,
                                        "participant_roles": proster, "slide": slide})
        elif kind == "inject":
            resp = ev.get("responses") or {}
            if isinstance(resp, dict):
                resp = {str(k): _clean(v) for k, v in resp.items() if _clean(v)}
            else:
                resp = {"Team": _clean(resp)} if _clean(resp) else {}
            if resp:
                sess["entries"].append({"ts": ts, "kind": "inject", "slide": slide,
                                        "responses": resp})
        elif kind == "decision":
            answers = ev.get("answers") or {}
            labels = ev.get("labels") or {}
            if isinstance(answers, dict) and answers:
                sess["entries"].append({"ts": ts, "kind": "decision", "slide": slide,
                                        "answers": answers, "labels": labels})
        elif kind == "speech":
            # One final phrase from the browser speech-to-text (the speaker).
            text = _clean(ev.get("text"))
            if text:
                sess["entries"].append({"ts": ts, "kind": "speech", "text": text,
                                        "speaker": _clean(ev.get("speaker"))})
            else:
                return
        else:
            return
        sess["last_event"] = ts
        _write(sess["path"], self._render(sess, None, final=False))
        with self._lock:
            self._state = dict(self._state, captured=len(sess["entries"]),
                               transcript=sum(1 for e in sess["entries"] if e["kind"] == "speech"),
                               last_event=_now_str(ts), path=sess["path"])

    def _finish(self, reason="closed", deck_id=None):
        sess = self._session()
        if not sess:
            return
        if deck_id and sess.get("deck_id") and deck_id != sess.get("deck_id"):
            return                      # a late stop from another exercise
        now = time.time()
        sess["ended_ts"] = now
        sess["end_reason"] = reason
        text = self._render(sess, reason, final=True)
        _write(sess["path"], text)
        with self._lock:
            self._state = {"running": False, "path": sess["path"], "exercise": sess["deck_name"],
                           "started": _now_str(sess["started_ts"]),
                           "ended": _now_str(now), "reason": reason,
                           "captured": len(sess["entries"]),
                           "transcript": sum(1 for e in sess["entries"] if e["kind"] == "speech")}
        print("[notetaker] finished: %s (%s, %d captures) -> %s"
              % (sess["deck_name"], reason, len(sess["entries"]), os.path.basename(sess["path"])))

    # -- markdown -----------------------------------------------------------

    def _render(self, sess, reason, final):
        spoken = [e for e in sess["entries"] if e["kind"] == "speech"]
        written = len(sess["entries"]) - len(spoken)
        out = ["# Exercise notes - %s" % sess["deck_name"], ""]
        out.append("- **Deck:** %s" % sess["deck_name"])
        out.append("- **Started:** %s" % _now_str(sess["started_ts"]))
        if final:
            out.append("- **Ended:** %s (%s)" % (_now_str(sess.get("ended_ts")), reason))
            out.append("- **Notes captured:** %d" % written)
            out.append("- **Transcript lines:** %d" % len(spoken))
        else:
            out.append("- **Ended:** still running")
            out.append("- **Notes captured so far:** %d" % written)
            out.append("- **Transcript lines so far:** %d" % len(spoken))
        out.append("- **Written by:** DeckForge background notetaker (local only)")
        out.append("")

        if sess["roles"] or sess.get("participants") or sess.get("participant_roles"):
            out += ["## Participants", ""]
            proster = sess.get("participant_roles") or []
            if proster:
                for r in proster:
                    names = r.get("names") or []
                    out.append("- %s%s" % (r.get("role") or "",
                                           (": " + ", ".join(names)) if names else ""))
            else:
                if sess["roles"]:
                    out.append("- " + ", ".join(sess["roles"]))
                if sess.get("participants"):
                    out.append("- Names: " + ", ".join(sess["participants"]))
            out.append("")

        out += ["## Notes", ""]
        if not written:
            out += ["_Waiting for the first response._", ""]

        for e in sess["entries"]:
            if e["kind"] == "speech":
                continue                # listed in the transcript section below
            stamp = time.strftime("%H:%M:%S", time.localtime(e["ts"]))
            if e["kind"] == "roles":
                out.append("### %s - Roles selected" % stamp)
                out.append("")
                proster = e.get("participant_roles") or []
                if proster:
                    for r in proster:
                        names = r.get("names") or []
                        out.append("- %s%s" % (r.get("role") or "",
                                               (": " + ", ".join(names)) if names else ""))
                else:
                    if e["roles"]:
                        out.append("- " + ", ".join(e["roles"]))
                    if e.get("participants"):
                        out.append("- Participants: " + ", ".join(e["participants"]))
                out.append("")
            elif e["kind"] == "inject":
                out.append("### %s - %s" % (stamp, e["slide"] or "Inject"))
                out.append("")
                for role, text in e["responses"].items():
                    out.append("- **%s:** %s" % (role, text))
                out.append("")
            elif e["kind"] == "decision":
                out.append("### %s - %s" % (stamp, e["slide"] or "Decision"))
                out.append("")
                labels = e.get("labels") or {}
                for qidx in sorted(e["answers"], key=lambda k: int(k) if str(k).isdigit() else 0):
                    roles = e["answers"][qidx] or {}
                    label = _clean(labels.get(str(qidx)) or labels.get(qidx) or "")
                    out.append("**%s**" % (label or ("Q%s" % (int(qidx) + 1 if str(qidx).isdigit() else qidx))))
                    out.append("")
                    for role, text in roles.items():
                        out.append("- **%s:** %s" % (role, _clean(text)))
                    out.append("")

        out += ["## Transcript (voice)", ""]
        if not spoken:
            out += ["_No speech was transcribed._", ""]
        for e in spoken:
            stamp = time.strftime("%H:%M:%S", time.localtime(e["ts"]))
            who = (" (%s)" % e["speaker"]) if e.get("speaker") else ""
            out.append("- **%s**%s: %s" % (stamp, who, e["text"]))
            out.append("")

        if final:
            out += self._summary(sess)
        return "\n".join(out).rstrip() + "\n"

    def _summary(self, sess):
        out = ["## Coverage check", ""]
        inj_done = sorted({e["slide"] for e in sess["entries"] if e["kind"] == "inject"})
        dec_done = sorted({e["slide"] for e in sess["entries"] if e["kind"] == "decision"})
        out.append("- Inject slides with notes: %d of %d%s" % (
            len(inj_done), len(sess["injects"]),
            (" (" + ", ".join(inj_done) + ")") if inj_done else ""))
        out.append("- Decision slides with notes: %d of %d%s" % (
            len(dec_done), len(sess["decisions"]),
            (" (" + ", ".join(dec_done) + ")") if dec_done else ""))

        missing_inj = [n for n in sess["injects"] if n not in inj_done]
        missing_dec = [n for n in sess["decisions"] if n not in dec_done]
        if missing_inj:
            out.append("- Injects with no response: " + ", ".join(missing_inj))
        if missing_dec:
            out.append("- Decisions with no response: " + ", ".join(missing_dec))

        heard = []
        for e in sess["entries"]:
            texts = []
            if e["kind"] == "inject":
                texts = list((e.get("responses") or {}).keys())
            elif e["kind"] == "decision":
                for roles in (e.get("answers") or {}).values():
                    texts += list((roles or {}).keys())
            for t in texts:
                if t and t not in heard:
                    heard.append(t)
        silent = [r for r in (sess.get("roles") or []) if r not in heard]
        if heard:
            out.append("- Roles heard from: " + ", ".join(heard))
        if silent:
            out.append("- Roles selected but not heard: " + ", ".join(silent))
        out.append("")

        questions, follow_ups = [], []
        for e in sess["entries"]:
            if e["kind"] == "inject":
                pairs = [(r, t) for r, t in (e.get("responses") or {}).items()]
            elif e["kind"] == "decision":
                pairs = []
                for roles in (e.get("answers") or {}).values():
                    pairs += [(r, t) for r, t in (roles or {}).items()]
            elif e["kind"] == "speech":
                pairs = [(e.get("speaker") or "Speaker", e.get("text") or "")]
            else:
                pairs = []
            for role, text in pairs:
                where = "Transcript" if e["kind"] == "speech" else e["slide"]
                for q in _lines_with(text, ("?",)):
                    questions.append("%s (%s): %s" % (role, where, q))
                for f in _lines_with(text, _FOLLOW_UP_WORDS):
                    follow_ups.append("%s (%s): %s" % (role, where, f))

        out += ["## Open questions raised in the notes", ""]
        out += (["- " + q for q in dict.fromkeys(questions)] or ["- None found."])
        out += ["", "## Follow-up candidates", ""]
        out += (["- " + f for f in dict.fromkeys(follow_ups)] or ["- None found."])
        out += ["", "_These items are matched from the recorded words. Check them against "
                    "the recording before they go into the report._", ""]
        return out


# One notetaker for the server process.
NOTETAKER = Notetaker()
