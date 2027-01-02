#!/usr/bin/env python3
"""Confirm the secret-lifecycle behavior described in docker/supabase/README.md.

Three cases:
1. Old endpoint + old secret (read from the running container): should work.
2. Old endpoint + new secret (from the regenerated .env.supabase file): should fail.
3. New endpoint (new port from .env.supabase) + new secret: should fail because
   nothing is listening on that port yet.

This test never trusts the on-disk .env.supabase as the source of truth for the
running stack. It reads the live service key from the running container for case 1.
"""
import os
import subprocess
import sys

import urllib.error
import urllib.parse
import urllib.request
import json as _json


def run(cmd, cwd):
    """Run a subprocess command and return (returncode, stdout, stderr)."""
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def read_env_file(path):
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            env[key] = val
    return env


def service_key_from_running_container(cwd, compose_yaml, env_file):
    proc = run(
        ["docker", "compose", "-f", compose_yaml, "--env-file", env_file,
         "exec", "-T", "storage", "printenv", "SUPABASE_SERVICE_ROLE_KEY"],
        cwd=cwd,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Could not read service key from running container: {proc.stderr}")
    key = proc.stdout.strip()
    if not key:
        raise RuntimeError("Empty service key from container")
    return key


def round_trip(url, service_key, bucket, test_name):
    """Push, pull, and delete one object. Return (ok, details)."""
    headers = {
        "Authorization": "Bearer " + service_key,
        "apikey": service_key,
        "Content-Type": "application/json",
    }
    payload = {"test": test_name}
    body = _json.dumps(payload).encode("utf-8")

    name = f"lifecycle-{test_name}.json"
    path = "/object/%s/%s" % (urllib.parse.quote(bucket), urllib.parse.quote(name))

    def req(method, data=None):
        r = urllib.request.Request(url.rstrip("/") + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            exc.body = exc.read().decode("utf-8", errors="replace")
            raise

    try:
        req("PUT", body)
        got = req("GET")
        got_data = _json.loads(got)
        ok = got_data.get("test") == test_name
        req("DELETE")
        return ok, f"push/pull/delete OK; got={got_data}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code} {exc.reason}; body={exc.body}"
    except Exception as exc:
        return False, f"error: {type(exc).__name__}: {exc}"


def main():
    if len(sys.argv) < 3:
        print("Usage: python docker/supabase/secret_lifecycle_test.py <repo_root> <env_file>")
        sys.exit(2)

    cwd = sys.argv[1]
    env_file = sys.argv[2]
    compose_yaml = os.path.join(cwd, "docker/supabase/docker-compose.yml")

    env = read_env_file(env_file)
    new_key = env["SUPABASE_SERVICE_ROLE_KEY"]
    new_port = env.get("SUPABASE_PORT", "54321")
    new_url = env.get("SUPABASE_URL", f"http://127.0.0.1:{new_port}")
    bucket = env.get("SUPABASE_BUCKET", "deckforge-history")

    old_key = service_key_from_running_container(cwd, compose_yaml, env_file)
    old_url = "http://127.0.0.1:54321"

    results = []

    def check(label, url, key, expect_work, note):
        ok, details = round_trip(url, key, bucket, label)
        worked = ok
        good = (worked == expect_work)
        results.append((good, label, url, bool(key), worked, expect_work, details, note))
        status = "PASS" if good else "FAIL"
        print(f"[{status}] {label}: url={url} port_from_url={url.split(':')[-1]} key_present={bool(key)} expected_work={expect_work} worked={worked}")
        print(f"        details={details}")
        if note:
            print(f"        note={note}")

    print("env_file=", env_file)
    print("new_key_present_in_file=", bool(new_key))
    print("new_url_from_file=", new_url)
    print("new_port_from_file=", new_port)
    print("bucket=", bucket)
    print("old_url_used_in_tests=", old_url)
    print("old_key_read_from_container_present=", bool(old_key))
    print()

    check("old_endpoint_with_old_key", old_url, old_key, expect_work=True, note="running stack key, should work")
    check("old_endpoint_with_new_key", old_url, new_key, expect_work=False, note="regenerated key, should fail")
    check("new_endpoint_with_new_key", new_url, new_key, expect_work=False, note="new port not listened on yet, should fail")

    all_good = all(good for good, *rest in results)
    print()
    print("summary:")
    print("passed=", sum(1 for good, *rest in results if good))
    print("failed=", sum(1 for good, *rest in results if not good))
    print("all_expected_outcomes_matched=", all_good)
    sys.exit(0 if all_good else 1)


if __name__ == "__main__":
    main()
