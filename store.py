"""Persistent storage for DeckForge presentations (JSON file, thread-safe).

A deck is {id, name, slides: [{id, name, layout, body, data}], created, updated}.
"""

import json
import os
import re
import threading
import time
import uuid

from samples import SAMPLE_DECKS
import remote_store

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
FILE = os.path.join(DATA_DIR, "decks.json")
HISTORY_DIR = os.path.join(DATA_DIR, "history")

_lock = threading.Lock()
_REMOTE_SYNC_LOCK = threading.Lock()
_REMOTE_SYNC = {"dir": None, "at": 0.0}
_DECKS_SYNC_LOCK = threading.Lock()
_DECKS_SYNC = {"at": 0.0}
REMOTE_SYNC_MAX_AGE = 5.0


def _refresh_remote_history(force=False):
    """Pull recent history files from remote storage before a history read.

    Called by the history endpoints in the Store methods. It is skipped when
    the app is local-only. A short interval avoids a bucket listing on every
    call of one page load.
    """
    if not remote_store.configured():
        return
    now = time.time()
    with _REMOTE_SYNC_LOCK:
        if (not force and _REMOTE_SYNC["dir"] == HISTORY_DIR
                and now - _REMOTE_SYNC["at"] < REMOTE_SYNC_MAX_AGE):
            return
    remote_store.sync_down(HISTORY_DIR)
    with _REMOTE_SYNC_LOCK:
        _REMOTE_SYNC["dir"] = HISTORY_DIR
        _REMOTE_SYNC["at"] = time.time()


def _refresh_remote_decks(force=False):
    """Pull data/decks.json from remote storage.

    Called at server start before the server takes requests. Returns True when
    the local file changed and the in-memory decks must be reloaded.
    """
    if not remote_store.configured():
        return False
    now = time.time()
    with _DECKS_SYNC_LOCK:
        if not force and now - _DECKS_SYNC["at"] < REMOTE_SYNC_MAX_AGE:
            return False
    changed = remote_store.pull_decks(FILE)
    with _DECKS_SYNC_LOCK:
        _DECKS_SYNC["at"] = time.time()
    return changed


def _push_decks():
    """Upload data/decks.json after a deck change. A failed upload only logs."""
    remote_store.push_decks(FILE)


def _load():
    try:
        with open(FILE, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("decks"), list):
        return None
    return doc


def _save(doc):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    os.replace(tmp, FILE)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _slug(text, limit=40):
    """Filename-safe fragment for a completed run (ASCII, dash-separated)."""
    s = re.sub(r"[^A-Za-z0-9]+", "-", text or "").strip("-").lower()
    return s[:limit].strip("-") or "exercise"


def _history_filename(entry):
    date = str(entry.get("completed_date") or entry.get("completed_at") or _now())[:10]
    return "%s_%s_%s.json" % (
        date,
        _slug(entry.get("name") or entry.get("deck_name") or ""),
        entry.get("id") or uuid.uuid4().hex[:12],
    )


def _write_history(entry):
    """Persist one completed run as its own file under data/history/."""
    os.makedirs(HISTORY_DIR, exist_ok=True)
    path = os.path.join(HISTORY_DIR, _history_filename(entry))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(entry, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    remote_store.push_file(path)
    return path


def _read_history():
    """Every completed run on disk, newest first (by date, then record time)."""
    entries = []
    try:
        names = os.listdir(HISTORY_DIR)
    except OSError:
        return entries
    for name in names:
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(HISTORY_DIR, name), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("id"):
            entries.append(data)
    entries.sort(key=lambda e: (str(e.get("completed_date") or ""),
                                str(e.get("completed_at") or ""),
                                str(e.get("id") or "")), reverse=True)
    return entries


class Store:
    def __init__(self):
        doc = _load()
        if doc is None:
            # Back up a corrupt/legacy file before reseeding. The old DocForge
            # used data/templates.json; keep it around as a .bak.
            for legacy in (FILE, os.path.join(DATA_DIR, "templates.json")):
                if os.path.exists(legacy):
                    try:
                        os.replace(legacy, legacy + ".bak")
                    except OSError:
                        pass
            doc = {"decks": []}
            for d in SAMPLE_DECKS:
                doc["decks"].append(self._record(d["name"], d.get("slides")))
            _save(doc)
        self.doc = doc
        self._migrate_legacy_history()

    def _migrate_legacy_history(self):
        """Move history older versions kept inside decks.json into data/history/."""
        legacy = self.doc.get("completed_exercises")
        if not legacy:
            return
        for entry in legacy:
            if not isinstance(entry, dict):
                continue
            entry.setdefault("id", uuid.uuid4().hex[:12])
            entry.setdefault("completed_at", _now())
            _write_history(entry)
        self.doc["completed_exercises"] = []
        _save(self.doc)

    @staticmethod
    def _record(name, slides, injects=None, meta=None):
        return {
            "id": uuid.uuid4().hex[:12],
            "name": name,
            "slides": slides or [],
            "injects": injects or [],
            "meta": meta or {},
            "created": _now(),
            "updated": _now(),
        }

    def reload_decks(self):
        """Reload the decks from disk after a remote pull. Returns True on success."""
        with _lock:
            doc = _load()
            if doc is None:
                return False
            self.doc = doc
            return True

    def list_decks(self):
        with _lock:
            return [{"id": d["id"], "name": d["name"], "updated": d["updated"],
                     "slide_count": len(d["slides"])} for d in self.doc["decks"]]

    def get_deck(self, did):
        with _lock:
            for d in self.doc["decks"]:
                if d["id"] == did:
                    return dict(d)
            return None

    def create_deck(self, name, slides=None, injects=None, meta=None):
        with _lock:
            d = self._record(name, slides, injects, meta)
            self.doc["decks"].append(d)
            _save(self.doc)
            _push_decks()
            return dict(d)

    def update_deck(self, did, name=None, slides=None, injects=None, meta=None):
        with _lock:
            for d in self.doc["decks"]:
                if d["id"] == did:
                    if name is not None:
                        d["name"] = name
                    if slides is not None:
                        d["slides"] = slides
                    if injects is not None:
                        d["injects"] = injects
                    if meta is not None:
                        d["meta"] = meta
                    d["updated"] = _now()
                    _save(self.doc)
                    _push_decks()
                    return dict(d)
            return None

    def delete_deck(self, did):
        with _lock:
            before = len(self.doc["decks"])
            self.doc["decks"] = [d for d in self.doc["decks"] if d["id"] != did]
            if len(self.doc["decks"]) != before:
                _save(self.doc)
                _push_decks()
                return True
            return False

    # Completed exercises -- one JSON file per run in data/history/ (never in
    # decks.json, so history does not bloat the deck file or its deploys).
    # Test runs (run_type == "test" / is_test true) are kept on disk so they can
    # be identified and removed, but they never appear in the history listing.
    @staticmethod
    def _is_test_entry(ex):
        return bool(ex.get("is_test")) or str(ex.get("run_type") or "").lower() == "test"

    def list_completed_exercises(self, include_test=False):
        _refresh_remote_history()
        with _lock:
            items = _read_history()
            if include_test:
                return items
            return [e for e in items if not self._is_test_entry(e)]

    def add_completed_exercise(self, exercise_data):
        with _lock:
            entry = dict(exercise_data)
            entry["completed_at"] = _now()
            entry["id"] = uuid.uuid4().hex[:12]
            _write_history(entry)
            return entry

    def get_completed_exercise(self, exercise_id):
        _refresh_remote_history()
        with _lock:
            for ex in _read_history():
                if ex.get("id") == exercise_id:
                    return dict(ex)
            return None

    def completed_exercise_paths(self):
        """Return a map of exercise id -> history file path."""
        _refresh_remote_history()
        out = {}
        with _lock:
            try:
                names = os.listdir(HISTORY_DIR)
            except OSError:
                return out
            for name in names:
                if not name.endswith(".json"):
                    continue
                path = os.path.join(HISTORY_DIR, name)
                try:
                    with open(path, encoding="utf-8") as f:
                        data = json.load(f)
                except (OSError, ValueError):
                    continue
                if isinstance(data, dict) and data.get("id"):
                    out[data["id"]] = path
        return out

    def completed_exercise_path(self, exercise_id):
        """Return the history file path for one completed run, or None."""
        _refresh_remote_history()
        with _lock:
            try:
                names = os.listdir(HISTORY_DIR)
            except OSError:
                return None
            for name in names:
                if not name.endswith(".json"):
                    continue
                path = os.path.join(HISTORY_DIR, name)
                try:
                    with open(path, encoding="utf-8") as f:
                        data = json.load(f)
                except (OSError, ValueError):
                    continue
                if isinstance(data, dict) and data.get("id") == exercise_id:
                    return path
            return None

    def delete_completed_exercise(self, exercise_id):
        _refresh_remote_history()
        with _lock:
            try:
                names = os.listdir(HISTORY_DIR)
            except OSError:
                return False
            for name in names:
                if not name.endswith(".json"):
                    continue
                path = os.path.join(HISTORY_DIR, name)
                try:
                    with open(path, encoding="utf-8") as f:
                        data = json.load(f)
                except (OSError, ValueError):
                    continue
                if isinstance(data, dict) and data.get("id") == exercise_id:
                    try:
                        os.remove(path)
                        remote_store.delete_related(path)
                        return True
                    except OSError:
                        return False
            return False
