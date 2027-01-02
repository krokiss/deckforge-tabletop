"""Tests for remote_store.py with a fake Supabase Storage server.

Run with:  python -m unittest tests.test_remote_store
"""

import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import remote_store
import store
import transcript_review as tr


class _FakeHandler(BaseHTTPRequestHandler):
    files = {}
    uploads = 0

    def log_message(self, fmt, *args):
        pass

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _send(self, code, body=b"{}"):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _object_name(self):
        m = re.match(r"^/storage/v1/object/([^/]+)/(.+)$", self.path)
        if not m:
            return None
        return urllib.parse.unquote(m.group(2))

    def do_POST(self):
        body = self._body()
        if self.path.startswith("/storage/v1/object/list/"):
            names = sorted(self.files.keys())
            out = json.dumps([{"name": n} for n in names]).encode("utf-8")
            self._send(200, out)
            return
        name = self._object_name()
        if name:
            type(self).files[name] = body
            type(self).uploads += 1
            self._send(200, b"{}")
            return
        self._send(404, b"{}")

    def do_GET(self):
        name = self._object_name()
        if name and name in self.files:
            self._send(200, self.files[name])
        else:
            self._send(404, b"{}")

    def do_DELETE(self):
        name = self._object_name()
        if name and name in self.files:
            del self.files[name]
            self._send(200, b"{}")
        else:
            self._send(404, b"{}")


class RemoteStoreTests(unittest.TestCase):
    def setUp(self):
        _FakeHandler.files = {}
        _FakeHandler.uploads = 0
        store._REMOTE_SYNC["dir"] = None
        store._REMOTE_SYNC["at"] = 0.0
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _FakeHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.env = {
            "SUPABASE_URL": self.url,
            "SUPABASE_SERVICE_ROLE_KEY": "test-key",
            "SUPABASE_BUCKET": "deckforge-history",
        }
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def test_not_configured_does_nothing(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("SUPABASE_")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertFalse(remote_store.configured())
            path = os.path.join(self.tmp.name, "x.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{}")
            self.assertFalse(remote_store.push_file(path))
            res = remote_store.sync_down(self.tmp.name)
            self.assertFalse(res["configured"])

    def test_push_sync_and_delete(self):
        path = os.path.join(self.tmp.name, "2026-12-31_demo_abc.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"id": "abc", "name": "Demo"}, f)
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertTrue(remote_store.configured())
            self.assertTrue(remote_store.push_file(path))
            self.assertIn("2026-12-31_demo_abc.json", _FakeHandler.files)

            dest = tempfile.TemporaryDirectory()
            try:
                res = remote_store.sync_down(dest.name)
                self.assertEqual(res["downloaded"], 1)
                pulled = os.path.join(dest.name, "2026-12-31_demo_abc.json")
                with open(pulled, encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["id"], "abc")
                # A second sync writes nothing.
                self.assertEqual(remote_store.sync_down(dest.name)["downloaded"], 0)
            finally:
                dest.cleanup()

            _FakeHandler.files["2026-12-31_demo_abc.reviewed.json"] = b"{}"
            _FakeHandler.files["2026-12-31_demo_abc.grammar_decisions.json"] = b"{}"
            self.assertTrue(remote_store.delete_related(path))
            self.assertNotIn("2026-12-31_demo_abc.json", _FakeHandler.files)
            self.assertNotIn("2026-12-31_demo_abc.reviewed.json", _FakeHandler.files)
            self.assertNotIn("2026-12-31_demo_abc.grammar_decisions.json", _FakeHandler.files)

    def test_history_reads_pull_from_remote(self):
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(store, "HISTORY_DIR", self.tmp.name):
            _FakeHandler.files["2026-12-31_remote_def.json"] = json.dumps(
                {"id": "def", "name": "Remote", "completed_date": "2026-12-31"}
            ).encode("utf-8")
            st = store.Store.__new__(store.Store)
            items = st.list_completed_exercises()
            self.assertEqual([i["id"] for i in items], ["def"])
            # A newer remote file shows up on the next history call.
            _FakeHandler.files["2026-12-31_remote_ghi.json"] = json.dumps(
                {"id": "ghi", "name": "Second", "completed_date": "2026-12-31"}
            ).encode("utf-8")
            store._REMOTE_SYNC["dir"] = None
            self.assertIsNotNone(st.completed_exercise_path("ghi"))

    def test_history_save_and_delete_use_remote(self):
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(store, "HISTORY_DIR", self.tmp.name):
            path = store._write_history({"id": "abc", "name": "Demo",
                                         "completed_date": "2026-12-31"})
            name = os.path.basename(path)
            self.assertIn(name, _FakeHandler.files)
            self.assertTrue(store.Store.__new__(store.Store).delete_completed_exercise("abc"))
            self.assertNotIn(name, _FakeHandler.files)

    def test_server_start_pulls_history_before_serving(self):
        import urllib.request
        import server
        _FakeHandler.files["2026-12-31_boot_hij.json"] = json.dumps(
            {"id": "hij", "name": "Boot", "completed_date": "2026-12-31"}
        ).encode("utf-8")
        captured = []
        real_server = server.ThreadingHTTPServer

        def make_httpd(addr, handler):
            httpd = real_server(("127.0.0.1", 0), handler)
            captured.append(httpd)
            return httpd

        env = dict(self.env)
        env.pop("LANGUAGETOOL_URL", None)
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(store, "HISTORY_DIR", self.tmp.name), \
                mock.patch.object(server, "ThreadingHTTPServer", make_httpd), \
                mock.patch.object(sys, "argv", ["server.py", "--port", "0"]):
            thread = threading.Thread(target=server.main, daemon=True)
            thread.start()
            deadline = time.time() + 5
            while not captured and time.time() < deadline:
                time.sleep(0.02)
            self.assertTrue(captured, "server did not start")
            # The pull must be done before the server takes requests.
            pulled = os.path.join(self.tmp.name, "2026-12-31_boot_hij.json")
            self.assertTrue(os.path.isfile(pulled))
            try:
                url = "http://127.0.0.1:%d/healthz" % captured[0].server_address[1]
                with urllib.request.urlopen(url, timeout=5) as r:
                    health = json.loads(r.read().decode("utf-8"))
                self.assertEqual(health["history_storage"], "supabase")
            finally:
                captured[0].shutdown()
                captured[0].server_close()
                thread.join(timeout=5)

    def test_record_grammar_decisions_pushes_sidecar(self):
        path = os.path.join(self.tmp.name, "2026-12-31_demo_abc.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"id": "abc"}, f)
        with mock.patch.dict(os.environ, self.env, clear=True):
            tr.record_grammar_decisions(path, [{"question": "Q1", "offset": 4}], [])
        self.assertIn("2026-12-31_demo_abc.grammar_decisions.json", _FakeHandler.files)


if __name__ == "__main__":
    unittest.main(verbosity=2)
