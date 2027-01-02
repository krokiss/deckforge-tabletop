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
- pull_decks() copies the bucket copy of data/decks.json to the local disk
  at server start. push_decks() uploads it after each deck change. The
  bucket file is named decks.json and is not part of the history sync.

Without the environment variables the module does nothing, so local use and
tests stay unchanged. It uses only the Python standard library.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BUCKET = "deckforge-history"
DECKS_NAME = "decks.json"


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


def _delete(cfg, name):
    path = "/object/%s/%s" % (urllib.parse.quote(cfg[2]), urllib.parse.quote(name))
    try:
        _request(cfg, "DELETE", path)
        return True
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise


def push_file(path):
    """Upload one history file to the bucket. Returns True when uploaded."""
    cfg = _config()
    if not cfg or not path:
        return False
    name = os.path.basename(path)
    if not name.endswith(".json") or not os.path.isfile(path):
        return False
    try:
        with open(path, "rb") as f:
            data = f.read()
        _upload(cfg, name, data)
        return True
    except Exception as exc:  # noqa: BLE001 - keep the local save working
        print("[remote_store] upload failed for %s: %s" % (name, exc), file=sys.stderr)
        return False


def delete_related(path):
    """Delete a history file and its review sidecars from the bucket."""
    cfg = _config()
    if not cfg or not path:
        return False
    name = os.path.basename(path)
    stem = name[:-5] if name.endswith(".json") else name
    names = [name, stem + ".reviewed.json", stem + ".grammar_decisions.json"]
    ok = False
    for item in names:
        try:
            if _delete(cfg, item):
                ok = True
        except Exception as exc:  # noqa: BLE001 - local delete already done
            print("[remote_store] delete failed for %s: %s" % (item, exc), file=sys.stderr)
    return ok


def _upload_name(cfg, name, data, what=None):
    try:
        _upload(cfg, name, data)
        return True
    except Exception as exc:  # noqa: BLE001 - keep the local save working
        print("[remote_store] upload failed for %s: %s" % (what or name, exc), file=sys.stderr)
        return False


def push_decks(path):
    """Upload data/decks.json to the bucket. Returns True when uploaded."""
    cfg = _config()
    if not cfg or not path or not os.path.isfile(path):
        return False
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as exc:
        print("[remote_store] upload failed for %s: %s" % (DECKS_NAME, exc), file=sys.stderr)
        return False
    return _upload_name(cfg, DECKS_NAME, data, "decks.json")


def pull_decks(path):
    """Copy the bucket copy of data/decks.json to path.

    Returns True only when the local file changed. A missing bucket file or a
    file that is not a valid decks document leaves the local file unchanged.
    """
    cfg = _config()
    if not cfg or not path:
        return False
    try:
        data = _download(cfg, DECKS_NAME)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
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
    downloaded = 0
    failed = 0
    try:
        names = _list_names(cfg)
    except Exception as exc:  # noqa: BLE001 - the server still starts
        print("[remote_store] could not list bucket: %s" % exc, file=sys.stderr)
        return {"configured": True, "downloaded": 0, "failed": 1, "error": str(exc)}
    for name in names:
        if not name.endswith(".json") or name == DECKS_NAME:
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
    print("[remote_store] synced %d new history file(s), %d failed" % (downloaded, failed),
          file=sys.stderr)
    return {"configured": True, "downloaded": downloaded, "failed": failed}
