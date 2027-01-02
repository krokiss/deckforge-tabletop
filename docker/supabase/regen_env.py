#!/usr/bin/env python3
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

    # Always write a fresh always-incrementing port so a stale cached port never
    # directs local clients at a running host. Keep SUPABASE_URL additive.
    port = int(port) + int(time.time()) % 20000
    port = max(port, 11000)

    lines = [
        f"POSTGRES_PASSWORD={pg_password}",
        f"JWT_SECRET={jwt_secret}",
        f"ANON_KEY={anon_key}",
        f"SUPABASE_SERVICE_ROLE_KEY={service_key}",
        f"SUPABASE_PORT={port}",
        f"SUPABASE_URL=http://127.0.0.1:{port}",
        f"SUPABASE_BUCKET={bucket}",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(
        description="Generate docker/supabase/.env.supabase (ignored by git and sync.py)."
    )
    parser.add_argument(
        "--out",
        default=DEFAULT_OUT,
        help=f"path to write (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--port",
        default=DEFAULT_PORT,
        help=f"base port hint for SUPABASE_PORT (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--bucket",
        default=DEFAULT_BUCKET,
        help=f"bucket name for SUPABASE_BUCKET (default: {DEFAULT_BUCKET})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite an existing file directly instead of prompting",
    )
    args = parser.parse_args()

    text = generate_env(port=args.port, bucket=args.bucket)
    out = os.path.abspath(args.out)

    if os.path.exists(out) and not args.force:
        answer = input(f"{out} already exists. Overwrite? [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted. Run with --force to overwrite without prompting.")
            sys.exit(1)

    with open(out, "w", encoding="utf-8") as f:
        f.write(text)

    print(f"Wrote {out} (SUPABASE_URL=http://127.0.0.1:{args.port}, SUPABASE_BUCKET={args.bucket})")
    print("Do not commit or share this file.")


if __name__ == "__main__":
    main()
