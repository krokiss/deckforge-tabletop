"""Remote storage for hosted DeckForge instances.

Render's free tier has an ephemeral disk: files written under data/ are lost
when the instance redeploys or wakes from sleep. When SUPABASE_URL and a
Supabase key are set in the environment, this module keeps the data in a
Supabase Storage bucket as well as on the local disk:

- sync_down() copies every JSON history file in the bucket into
  data/history/ at server start.
- push_file() uploads one history file after the server writes it.
- delete_related() removes a history file and its sidecars from the bucket
  when an exercise is deleted.
- Failed uploads and deletes go into a pending queue (a file named
  .remote_pending in the folder of the file). The next sync retries them.
  A history file with a queued delete is never pulled back from the bucket.
- pull_decks() copies the bucket copy of data/decks.json to the local disk
  at server start. push_decks() uploads it after each deck change. The
  bucket file is named decks.json and is not part of the history sync.

Without the environment variables the module does nothing, so local use and
tests stay unchanged. It uses only the Python standard library.
"""

import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BUCKET = "deckforge-history"
DECKS_NAME = "decks.json"
PENDING_NAME = ".remote_pending"
_PENDING_LOCK = threading.Lock()


def _config():
    """Return (project_url, key, bucket) from the environment, or None."""
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
           or os.environ.get("SUPABASE_PUBLISHABLE_KEY")
           or os.environ.get("SUPABASE_ANON_KEY")
           or "").strip()
    bucket = os.environ.get("SUPABASE_BUCKET", "").strip() or DEFAULT_BUCKET
    if not url or not key:
        return None
    return url, key, bucket


def configured():
    """True when remote history storage is set up."""
    return _config() is not None


def _base_url(url):
    if url.endswith("/storage/v1"):
        return url
    return url + "/storage/v1"


def _headers(cfg, extra=None):
    url, key, bucket = cfg
    hdrs = {"apikey": key, "Authorization": "Bearer " + key}
    hdrs.update(extra or {})
    return hdrs


def _request(cfg, method, path, data=None, headers=None, timeout=30):
    url = _base_url(cfg[0]) + path
    hdrs = _headers(cfg, headers)
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _list_names(cfg, limit=100):
    """List every file name in the bucket."""
    names = []
    offset = 0
    while True:
        body = json.dumps({
            "prefix": "",
            "limit": limit,
            "offset": offset,
            "sortBy": {"column": "name", "order": "asc"},
        }).encode("utf-8")
        raw = _request(cfg, "POST", "/object/list/" + urllib.parse.quote(cfg[2]),
                       data=body, headers={"Content-Type": "application/json"})
        page = json.loads(raw.decode("utf-8") or "[]")
        if not isinstance(page, list) or not page:
            break
        for item in page:
            name = item.get("name") if isinstance(item, dict) else None
            if name and "/" not in name:
                names.append(name)
        if len(page) < limit:
            break
        offset += limit
    return names


def _download(cfg, name):
    path = "/object/%s/%s" % (urllib.parse.quote(cfg[2]), urllib.parse.quote(name))
    return _request(cfg, "GET", path)


def _upload(cfg, name, data):
    path = "/object/%s/%s" % (urllib.parse.quote(cfg[2]), urllib.parse.quote(name))
    _request(cfg, "POST", path, data=data, headers={
        "Content-Type": "application/json",
        "x-upsert": "true",
    }, timeout=60)


def _is_not_found(exc):
    """True when Supabase Storage reports a missing object.

    Supabase Storage returns HTTP 400 with statusCode "404" / error
    "not_found" / code "NoSuchKey" instead of HTTP 404 for missing objects.
    """
    if exc.code == 404:
        return True
    if exc.code != 400:
        return False
    try:
        data = json.loads(exc.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    return (
        str(data.get("statusCode", "")) == "404"
        or str(data.get("error", "")).lower() == "not_found"
        or data.get("code") == "NoSuchKey"
    )


def _delete(cfg, name):
    path = "/object/%s/%s" % (urllib.parse.quote(cfg[2]), urllib.parse.quote(name))
    try:
        _request(cfg, "DELETE", path)
        return True
    except urllib.error.HTTPError as exc:
        if _is_not_found(exc):
            return False
        raise


def _pending_file(directory):
    return os.path.join(directory, PENDING_NAME)


def _read_pending(directory):
    """Return the pending queue of one folder as {bucket_name: entry}."""
    try:
        with open(_pending_file(directory), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)}


def _write_pending(directory, pending):
    path = _pending_file(directory)
    if not pending:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    try:
        os.makedirs(directory, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(pending, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError as exc:  # noqa: BLE001 - keep the local data working
        print("[remote_store] could not write pending queue: %s" % exc, file=sys.stderr)


def _set_pending(directory, name, entry):
    with _PENDING_LOCK:
        pending = _read_pending(directory)
        pending[name] = entry
        _write_pending(directory, pending)


def _clear_pending(directory, name):
    with _PENDING_LOCK:
        pending = _read_pending(directory)
        if name in pending:
            del pending[name]
            _write_pending(directory, pending)


def retry_pending(directory):
    """Retry queued uploads and deletes for files in one folder.

    An entry stays in the queue when the retry fails, so the next sync tries
    again. Returns counts of done uploads, done deletes, and failures.
    """
    result = {"uploads": 0, "deletes": 0, "failed": 0}
    cfg = _config()
    if not cfg or not directory:
        return result
    with _PENDING_LOCK:
        pending = _read_pending(directory)
    for name, entry in list(pending.items()):
        op = entry.get("op")
        try:
            if op == "upload":
                path = entry.get("path") or os.path.join(directory, name)
                if os.path.isfile(path):
                    with open(path, "rb") as f:
                        data = f.read()
                    _upload(cfg, name, data)
                    result["uploads"] += 1
                _clear_pending(directory, name)
            elif op == "delete":
                _delete(cfg, name)
                _clear_pending(directory, name)
                result["deletes"] += 1
            else:
                _clear_pending(directory, name)
        except Exception as exc:  # noqa: BLE001 - keep the entry for the next try
            result["failed"] += 1
            print("[remote_store] retry failed for %s: %s" % (name, exc), file=sys.stderr)
    if result["uploads"] or result["deletes"] or result["failed"]:
        print("[remote_store] retried %d upload(s), %d delete(s), %d failed"
              % (result["uploads"], result["deletes"], result["failed"]), file=sys.stderr)
    return result


def push_file(path):
    """Upload one history file to the bucket. Returns True when uploaded.

    A failed upload is put in the pending queue, so the next sync retries it.
    """
    cfg = _config()
    if not cfg or not path:
        return False
    name = os.path.basename(path)
    if not name.endswith(".json") or not os.path.isfile(path):
        return False
    directory = os.path.dirname(path) or "."
    try:
        with open(path, "rb") as f:
            data = f.read()
        _upload(cfg, name, data)
        _clear_pending(directory, name)
        return True
    except Exception as exc:  # noqa: BLE001 - keep the local save working
        print("[remote_store] upload failed for %s: %s (will retry)" % (name, exc),
              file=sys.stderr)
        _set_pending(directory, name, {"op": "upload", "path": path})
        return False


def delete_related(path):
    """Delete a history file and its review sidecars from the bucket.

    A failed delete is put in the pending queue, so a deleted exercise does
    not come back on the next pull and the delete is tried again.
    """
    cfg = _config()
    if not cfg or not path:
        return False
    directory = os.path.dirname(path) or "."
    name = os.path.basename(path)
    stem = name[:-5] if name.endswith(".json") else name
    names = [name, stem + ".reviewed.json", stem + ".grammar_decisions.json"]
    ok = False
    for item in names:
        try:
            if _delete(cfg, item):
                ok = True
            _clear_pending(directory, item)
        except Exception as exc:  # noqa: BLE001 - local delete already done
            print("[remote_store] delete failed for %s: %s (will retry)" % (item, exc),
                  file=sys.stderr)
            _set_pending(directory, item, {"op": "delete"})
    return ok


def push_decks(path):
    """Upload data/decks.json to the bucket. Returns True when uploaded.

    A failed upload is put in the pending queue, so the next sync retries it.
    """
    cfg = _config()
    if not cfg or not path or not os.path.isfile(path):
        return False
    directory = os.path.dirname(path) or "."
    if _read_pending(directory):
        # Send a previously failed decks upload again before the new copy.
        retry_pending(directory)
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as exc:
        print("[remote_store] upload failed for %s: %s" % (DECKS_NAME, exc), file=sys.stderr)
        return False
    try:
        _upload(cfg, DECKS_NAME, data)
        _clear_pending(directory, DECKS_NAME)
        return True
    except Exception as exc:  # noqa: BLE001 - keep the local save working
        print("[remote_store] upload failed for %s: %s (will retry)" % (DECKS_NAME, exc),
              file=sys.stderr)
        _set_pending(directory, DECKS_NAME, {"op": "upload", "path": path})
        return False


def pull_decks(path):
    """Copy the bucket copy of data/decks.json to path.

    Returns True only when the local file changed. A missing bucket file or a
    file that is not a valid decks document leaves the local file unchanged.
    """
    cfg = _config()
    if not cfg or not path:
        return False
    directory = os.path.dirname(path) or "."
    if _read_pending(directory):
        # Retry a failed decks upload before the pull.
        retry_pending(directory)
    try:
        data = _download(cfg, DECKS_NAME)
    except urllib.error.HTTPError as exc:
        if _is_not_found(exc):
            return False
        print("[remote_store] download failed for %s: %s" % (DECKS_NAME, exc), file=sys.stderr)
        return False
    except Exception as exc:  # noqa: BLE001 - the server still starts
        print("[remote_store] download failed for %s: %s" % (DECKS_NAME, exc), file=sys.stderr)
        return False
    try:
        doc = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        doc = None
    if not isinstance(doc, dict) or not isinstance(doc.get("decks"), list):
        print("[remote_store] %s in the bucket is not a valid decks file" % DECKS_NAME,
              file=sys.stderr)
        return False
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except OSError:
        pass
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return True


def sync_down(history_dir):
    """Copy every JSON history file from the bucket into history_dir."""
    cfg = _config()
    if not cfg:
        return {"configured": False, "downloaded": 0, "failed": 0}
    os.makedirs(history_dir, exist_ok=True)
    # Retry queued uploads and deletes first. A failed save goes up now, and a
    # deleted exercise is removed from the bucket, not pulled back.
    retried = retry_pending(history_dir)
    downloaded = 0
    failed = 0
    try:
        names = _list_names(cfg)
    except Exception as exc:  # noqa: BLE001 - the server still starts
        print("[remote_store] could not list bucket: %s" % exc, file=sys.stderr)
        return {"configured": True, "downloaded": 0, "failed": 1, "error": str(exc)}
    pending = _read_pending(history_dir)
    for name in names:
        if not name.endswith(".json") or name == DECKS_NAME:
            continue
        if name in pending:
            # Queued delete (do not bring the file back) or queued upload
            # (the local copy is newer than the bucket copy).
            continue
        try:
            data = _download(cfg, name)
        except Exception as exc:  # noqa: BLE001 - skip one bad file
            print("[remote_store] download failed for %s: %s" % (name, exc), file=sys.stderr)
            failed += 1
            continue
        dest = os.path.join(history_dir, name)
        try:
            with open(dest, "rb") as f:
                if f.read() == data:
                    continue
        except OSError:
            pass
        tmp = dest + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
        downloaded += 1
    print("[remote_store] synced %d new history file(s), %d failed, %d retried"
          % (downloaded, failed, retried["uploads"] + retried["deletes"]),
          file=sys.stderr)
    return {"configured": True, "downloaded": downloaded, "failed": failed,
            "retried": retried["uploads"] + retried["deletes"]}
