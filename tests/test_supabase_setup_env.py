"""Tests for docker/supabase/setup_env.py.

Run with:  python -m unittest tests.test_supabase_setup_env
"""

import base64
import hashlib
import hmac
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUP_ENV_PATH = os.path.join(ROOT, "docker", "supabase", "setup_env.py")

_SPEC = importlib.util.spec_from_file_location("supabase_setup_env", SETUP_ENV_PATH)
setup_env = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(setup_env)


def _b64url_decode(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _parse_env(text):
    values = {}
    for line in text.splitlines():
        if line and "=" in line:
            key, val = line.split("=", 1)
            values[key] = val
    return values


class TestSupabaseSetupEnv(unittest.TestCase):
    def test_generate_env_has_required_keys_and_valid_jwts(self):
        text = setup_env.generate_env(port=55432, bucket="test-bucket")
        self.assertNotIn("\r", text)
        env = _parse_env(text)

        required = (
            "POSTGRES_PASSWORD",
            "JWT_SECRET",
            "ANON_KEY",
            "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_PORT",
            "SUPABASE_URL",
            "SUPABASE_BUCKET",
        )
        for key in required:
            self.assertIn(key, env)
            self.assertTrue(env[key], f"{key} must not be empty")

        self.assertEqual(env["SUPABASE_PORT"], "55432")
        self.assertEqual(env["SUPABASE_URL"], "http://127.0.0.1:55432")
        self.assertEqual(env["SUPABASE_BUCKET"], "test-bucket")
        self.assertRegex(env["POSTGRES_PASSWORD"], r"^[0-9a-f]{48}$")
        self.assertRegex(env["JWT_SECRET"], r"^[0-9a-f]{64}$")

        for key_name, expected_role in (
            ("ANON_KEY", "anon"),
            ("SUPABASE_SERVICE_ROLE_KEY", "service_role"),
        ):
            parts = env[key_name].split(".")
            self.assertEqual(len(parts), 3)
            header_b64, payload_b64, sig_b64 = parts

            expected_sig = hmac.new(
                env["JWT_SECRET"].encode("utf-8"),
                f"{header_b64}.{payload_b64}".encode("ascii"),
                hashlib.sha256,
            ).digest()
            self.assertTrue(hmac.compare_digest(_b64url_decode(sig_b64), expected_sig))

            header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
            self.assertEqual(header, {"alg": "HS256", "typ": "JWT"})

            claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
            self.assertEqual(claims["role"], expected_role)
            self.assertEqual(claims["iss"], "supabase")
            self.assertGreater(claims["exp"], claims["iat"])

    def test_generate_env_uses_fresh_secrets(self):
        first = _parse_env(setup_env.generate_env())
        second = _parse_env(setup_env.generate_env())
        self.assertNotEqual(first["POSTGRES_PASSWORD"], second["POSTGRES_PASSWORD"])
        self.assertNotEqual(first["JWT_SECRET"], second["JWT_SECRET"])
        self.assertNotEqual(first["SUPABASE_SERVICE_ROLE_KEY"], second["SUPABASE_SERVICE_ROLE_KEY"])

    def test_main_writes_without_printing_secrets_and_respects_force(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = os.path.join(td, "nested", ".env.supabase")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = setup_env.main(["--out", out_path, "--port", "54399", "--bucket", "my-bucket"])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(out_path))

            with open(out_path, "rb") as f:
                raw = f.read()
            self.assertNotIn(b"\r", raw)
            first_text = raw.decode("utf-8")
            first_env = _parse_env(first_text)
            self.assertEqual(first_env["SUPABASE_URL"], "http://127.0.0.1:54399")
            self.assertEqual(first_env["SUPABASE_BUCKET"], "my-bucket")

            printed = buf.getvalue()
            for secret_key in ("POSTGRES_PASSWORD", "JWT_SECRET", "ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
                self.assertNotIn(first_env[secret_key], printed)

            # Without --force, existing file stays unchanged.
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc = setup_env.main(["--out", out_path])
            self.assertEqual(rc, 0)
            with open(out_path, encoding="utf-8") as f:
                self.assertEqual(f.read(), first_text)
            self.assertIn("already exists", buf2.getvalue())

            # With --force, existing file is replaced with new secrets.
            buf3 = io.StringIO()
            with redirect_stdout(buf3):
                rc = setup_env.main(["--out", out_path, "--force"])
            self.assertEqual(rc, 0)
            with open(out_path, encoding="utf-8") as f:
                second_env = _parse_env(f.read())
            self.assertNotEqual(second_env["JWT_SECRET"], first_env["JWT_SECRET"])
            self.assertNotIn(second_env["JWT_SECRET"], buf3.getvalue())


if __name__ == "__main__":
    unittest.main()
