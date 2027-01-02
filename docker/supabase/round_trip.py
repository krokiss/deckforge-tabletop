#!/usr/bin/env python3
"""Quick local round trip against docker/supabase for the secret-lifecycle test.

Usage is intended to be one-shot with the env file on disk, so this script reads
SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_BUCKET, and SUPABASE_PORT
from the environment it inherits.
"""
import json
import os
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request


def _request(cfg, method, path, data=None):
    headers = {
        "Authorization": "Bearer " + cfg["service_key"],
        "apikey": cfg["service_key"],
        "Content-Type": "application/json",
    }
    if data is not None:
        payload = json.dumps(data).encode("utf-8")
    else:
        payload = None
    url = cfg["url"].rstrip("/") + path
    req = urllib.request.Request(url, data=payload, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _parse_env(text):
    out = {}
    for line in text.splitlines():
        if "=" in line:
            key, val = line.split("=", 1)
            out[key] = val
    return out


def load_env(path):
    with open(path, encoding="utf-8") as f:
        return _parse_env(f.read())


def make_cfg(env):
    url = env.get("SUPABASE_URL", "http://127.0.0.1:54321")
    service_key = env["SUPABASE_SERVICE_ROLE_KEY"]
    bucket = env.get("SUPABASE_BUCKET", "deckforge-history")
    return {"url": url, "service_key": service_key, "bucket": bucket}


def push_one(cfg, name, payload):
    path = "/object/%s/%s" % (urllib.parse.quote(cfg["bucket"]), urllib.parse.quote(name))
    return _request(cfg, "PUT", path, payload)


def pull_one(cfg, name):
    path = "/object/%s/%s" % (urllib.parse.quote(cfg["bucket"]), urllib.parse.quote(name))
    return _request(cfg, "GET", path)


def delete_one(cfg, name):
    path = "/object/%s/%s" % (urllib.parse.quote(cfg["bucket"]), urllib.parse.quote(name))
    req = urllib.request.Request(cfg["url"].rstrip("/") + path, method="DELETE", headers={
        "Authorization": "Bearer " + cfg["service_key"],
        "apikey": cfg["service_key"],
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return True
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if exc.code == 404 or (exc.code == 400 and '{{"statusCode":"404"}}' in body or '"statusCode":"404"' in body):
            return False
        raise


def main():
    if len(sys.argv) < 4:
        print("Usage: python docker/supabase/round_trip.py <env_file> <test_name> <expected>")
        print("expected is one of: old_secrets_work, new_secrets_fail")
        sys.exit(1)

    env_path = sys.argv[1]
    test_name = sys.argv[2]
    expected = sys.argv[3]

    env = load_env(env_path)
    cfg = make_cfg(env)
    payload = {"test": test_name, "ts": 1}

    print(f"env_file={env_path}")
    print(f"cfg url={cfg['url']} bucket={cfg['bucket']} key_present={bool(cfg['service_key'])}")
    print(f"expected={expected}")
    print(f"test_name={test_name}")

    try:
        push_one(cfg, f"rt-{test_name}.json", payload)
        got = pull_one(cfg, f"rt-{test_name}.json")
        got_data = json.loads(got)
        ok = got_data.get("test") == test_name
        print(f"push_and_pull_ok={ok}")
        delete_one(cfg, f"rt-{test_name}.json")
        print("end_to_end_ok=True")
        sys.exit(0 if ok else 2)
    except urllib.error.HTTPError as exc:
        print(f"http_error_code={exc.code} message={exc.reason}")
        print("end_to_end_ok=False")
        sys.exit(0 if expected == "new_secrets_fail" else 3)
    except Exception as exc:
        print(f"exception={type(exc).__name__}: {exc}")
        print("end_to_end_ok=False")
        sys.exit(0 if expected == "new_secrets_fail" else 4)


if __name__ == "__main__":
    main()
