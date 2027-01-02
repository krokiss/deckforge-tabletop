"""Tests for docker/supabase/init_bucket.py with a fake Storage HTTP server.

Run with:  python -m unittest tests.test_supabase_init_bucket
"""

import importlib.util
import io
import json
import os
import threading
import unittest
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INIT_BUCKET_PATH = os.path.join(ROOT, "docker", "supabase", "init_bucket.py")

_SPEC = importlib.util.spec_from_file_location("supabase_init_bucket", INIT_BUCKET_PATH)
init_bucket = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(init_bucket)


class _FakeStorageHandler(BaseHTTPRequestHandler):
    buckets = {}
    requests = []
    post_override = None

    def log_message(self, fmt, *args):
        pass

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8"))
        self.requests.append((
            "POST",
            self.path,
            {k.lower(): v for k, v in self.headers.items()},
            data,
        ))
        if self.post_override is not None:
            code, payload = self.post_override
            self._send_json(code, payload)
            return
        if self.path != "/bucket":
            self._send_json(404, {"message": "Not found"})
            return
        name = data["name"]
        if name in self.buckets:
            self._send_json(409, {"error": "Duplicate", "message": "The resource already exists"})
            return
        self.buckets[name] = {
            "id": data["id"],
            "name": name,
            "public": bool(data.get("public")),
        }
        self._send_json(200, {"name": name})

    def do_GET(self):
        self.requests.append(("GET", self.path, {k.lower(): v for k, v in self.headers.items()}, None))
        prefix = "/bucket/"
        if not self.path.startswith(prefix):
            self._send_json(404, {"message": "Not found"})
            return
        name = urllib.parse.unquote(self.path[len(prefix):])
        if name not in self.buckets:
            self._send_json(404, {"message": "Bucket not found"})
            return
        self._send_json(200, self.buckets[name])


class TestSupabaseInitBucket(unittest.TestCase):
    def setUp(self):
        _FakeStorageHandler.buckets = {}
        _FakeStorageHandler.requests = []
        _FakeStorageHandler.post_override = None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeStorageHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.service_key = "test-service-role-secret-value"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def _run_main(self, bucket="deckforge-history", base_url=None):
        out = io.StringIO()
        err = io.StringIO()
        env = {
            "STORAGE_INTERNAL_URL": self.base_url if base_url is None else base_url,
            "SERVICE_KEY": self.service_key,
            "BUCKET_NAME": bucket,
        }
        with redirect_stdout(out), redirect_stderr(err):
            rc = init_bucket.main(env)
        return rc, out.getvalue(), err.getvalue()

    def test_creates_and_verifies_private_bucket(self):
        rc, out, err = self._run_main(base_url=self.base_url + "/")
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertIn("Created private bucket 'deckforge-history'", out)
        self.assertIn("Verified private bucket 'deckforge-history'", out)
        self.assertNotIn(self.service_key, out)

        self.assertEqual(len(_FakeStorageHandler.requests), 2)
        method, path, headers, body = _FakeStorageHandler.requests[0]
        self.assertEqual((method, path), ("POST", "/bucket"))
        self.assertEqual(headers.get("apikey"), self.service_key)
        self.assertEqual(headers.get("authorization"), f"Bearer {self.service_key}")
        self.assertEqual(body, {
            "id": "deckforge-history",
            "name": "deckforge-history",
            "public": False,
        })
        self.assertEqual(_FakeStorageHandler.requests[1][:2], ("GET", "/bucket/deckforge-history"))
        self.assertFalse(_FakeStorageHandler.buckets["deckforge-history"]["public"])

    def test_already_exists_409_succeeds_when_private(self):
        _FakeStorageHandler.buckets["deckforge-history"] = {
            "id": "deckforge-history",
            "name": "deckforge-history",
            "public": False,
        }
        rc, out, err = self._run_main()
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertIn("already exists", out)
        self.assertIn("Verified private bucket 'deckforge-history'", out)

    def test_already_exists_400_succeeds_when_private(self):
        _FakeStorageHandler.buckets["deckforge-history"] = {
            "id": "deckforge-history",
            "name": "deckforge-history",
            "public": False,
        }
        _FakeStorageHandler.post_override = (400, {"message": "Bucket already exists"})
        rc, out, err = self._run_main()
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertIn("already exists", out)
        self.assertIn("Verified private bucket 'deckforge-history'", out)

    def test_fails_when_existing_bucket_is_public(self):
        _FakeStorageHandler.buckets["deckforge-history"] = {
            "id": "deckforge-history",
            "name": "deckforge-history",
            "public": True,
        }
        rc, out, err = self._run_main()
        self.assertEqual(rc, 1)
        self.assertIn("public", err)
        self.assertNotIn("Verified private bucket", out)
        self.assertNotIn(self.service_key, out + err)

    def test_fails_on_unexpected_create_error_without_get(self):
        _FakeStorageHandler.post_override = (500, {"message": "database down"})
        rc, out, err = self._run_main()
        self.assertEqual(rc, 1)
        self.assertIn("HTTP 500", err)
        self.assertNotIn(self.service_key, out + err)
        self.assertEqual([r[0] for r in _FakeStorageHandler.requests], ["POST"])

    def test_missing_env_returns_error(self):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = init_bucket.main({})
        self.assertEqual(rc, 1)
        self.assertIn("missing environment variable", err.getvalue())


if __name__ == "__main__":
    unittest.main()
