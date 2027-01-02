#!/usr/bin/env python3
"""Create and verify the private Supabase Storage bucket for local Docker.

Uses only the Python standard library. Never prints SERVICE_KEY.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def _is_already_exists(status_code, detail):
    lower = detail.lower()
    return status_code in (400, 409) and ("already exists" in lower or "duplicate" in lower)


def ensure_private_bucket(base_url, service_key, bucket_name, timeout=30):
    """Create bucket_name as a private bucket if missing, then verify it is private.

    Returns "created" or "exists". Raises RuntimeError on failure.
    """
    base = base_url.rstrip("/")
    hdrs = {
        "apikey": service_key,
        "Authorization": "Bearer " + service_key,
        "Content-Type": "application/json",
    }
    body = json.dumps({"id": bucket_name, "name": bucket_name, "public": False}).encode("utf-8")
    req = urllib.request.Request(base + "/bucket", data=body, method="POST", headers=hdrs)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            print(f"Created private bucket '{bucket_name}' (HTTP {resp.status})")
            state = "created"
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        if _is_already_exists(exc.code, detail):
            print(f"Bucket '{bucket_name}' already exists")
            state = "exists"
        else:
            raise RuntimeError(
                f"Failed to create bucket '{bucket_name}': HTTP {exc.code} {detail}"
            ) from exc

    check_url = base + "/bucket/" + urllib.parse.quote(bucket_name, safe="")
    check = urllib.request.Request(check_url, method="GET", headers=hdrs)
    try:
        with urllib.request.urlopen(check, timeout=timeout) as resp:
            info = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Failed to verify bucket '{bucket_name}': HTTP {exc.code} {detail}"
        ) from exc

    if not isinstance(info, dict):
        raise RuntimeError(f"Unexpected bucket response for '{bucket_name}'")
    if info.get("public"):
        raise RuntimeError(f"Bucket '{bucket_name}' is public")

    print(f"Verified private bucket '{bucket_name}'")
    return state


def main(env=None):
    source = os.environ if env is None else env
    missing = [name for name in ("STORAGE_INTERNAL_URL", "SERVICE_KEY", "BUCKET_NAME")
               if not source.get(name, "").strip()]
    if missing:
        print(f"ERROR: missing environment variable(s): {', '.join(missing)}", file=sys.stderr)
        return 1

    try:
        ensure_private_bucket(
            source["STORAGE_INTERNAL_URL"],
            source["SERVICE_KEY"],
            source["BUCKET_NAME"],
        )
    except Exception as exc:  # noqa: BLE001 - report clean error for container exit status
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
