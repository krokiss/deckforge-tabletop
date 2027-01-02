#!/usr/bin/env python3
"""Generate a local .env.supabase file for docker/supabase/docker-compose.yml.

Uses only the Python standard library. Never prints generated secrets.
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time

DEFAULT_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env.supabase")
DEFAULT_PORT = 54321
DEFAULT_BUCKET = "deckforge-history"


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _sign_jwt(secret, role, now=None, years=10):
    iat = int(time.time() if now is None else now)
    exp = iat + int(years * 365 * 24 * 3600)
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url(json.dumps(
        {"role": role, "iss": "supabase", "iat": iat, "exp": exp},
        separators=(",", ":"),
    ).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url(sig)}"


def generate_env(port=DEFAULT_PORT, bucket=DEFAULT_BUCKET):
    # Hex strings are safe in Postgres URIs, shell scripts, and Compose env files.
    pg_password = secrets.token_hex(24)
    jwt_secret = secrets.token_hex(32)
    anon_key = _sign_jwt(jwt_secret, "anon")
    service_key = _sign_jwt(jwt_secret, "service_role")
    lines = [
        f"POSTGRES_PASSWORD={pg_password}",
        f"JWT_SECRET={jwt_secret}",
        f"ANON_KEY={anon_key}",
        f"SUPABASE_SERVICE_ROLE_KEY={service_key}",
        f"SUPABASE_PORT={port}",
        f"SUPABASE_URL=http://127.0.0.1:{port}",
        f"SUPABASE_BUCKET={bucket}",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create .env.supabase for local Docker Supabase Storage.")
    parser.add_argument("--out", default=DEFAULT_OUT, help="Output env file path.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Local gateway port (default: 54321).")
    parser.add_argument("--bucket", default=DEFAULT_BUCKET, help="Bucket name (default: deckforge-history).")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing env file.")
    args = parser.parse_args(argv)

    if os.path.exists(args.out) and not args.force:
        print(f"File already exists: {args.out} (use --force to replace it)")
        return 0

    parent = os.path.dirname(os.path.abspath(args.out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(generate_env(port=args.port, bucket=args.bucket))
    try:
        os.chmod(args.out, 0o600)
    except OSError:
        pass
    print(f"Wrote {args.out} (SUPABASE_URL=http://127.0.0.1:{args.port}, SUPABASE_BUCKET={args.bucket})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
