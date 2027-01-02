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
    delete_attempts = 0
    fail_uploads = False
    fail_deletes = False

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
            if type(self).fail_uploads:
                self._send(500, b"{}")
                return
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
        if name:
            type(self).delete_attempts += 1
            if type(self).fail_deletes:
                self._send(500, b"{}")
                return
        if name and name in self.files:
            del self.files[name]
            self._send(200, b"{}")
        else:
            self._send(404, b"{}")


class RemoteStoreTests(unittest.TestCase):
    def setUp(self):
        _FakeHandler.files = {}
        _FakeHandler.uploads = 0
        _FakeHandler.delete_attempts = 0
        _FakeHandler.fail_uploads = False
        _FakeHandler.fail_deletes = False
        store._REMOTE_SYNC["dir"] = None
        store._REMOTE_SYNC["at"] = 0.0
        store._DECKS_SYNC["at"] = 0.0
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

    def test_failed_upload_is_retried_on_next_sync(self):
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(store, "HISTORY_DIR", self.tmp.name):
            _FakeHandler.fail_uploads = True
            path = store._write_history({"id": "abc", "name": "Demo",
                                         "completed_date": "2026-12-31"})
            name = os.path.basename(path)
            # The local save worked, the upload failed and is queued.
            self.assertTrue(os.path.isfile(path))
            self.assertNotIn(name, _FakeHandler.files)
            self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, ".remote_pending")))
            # The bucket works again: the next history read retries the upload.
            _FakeHandler.fail_uploads = False
            store._REMOTE_SYNC["dir"] = None
            items = store.Store.__new__(store.Store).list_completed_exercises()
            self.assertEqual([i["id"] for i in items], ["abc"])
            self.assertIn(name, _FakeHandler.files)
            self.assertFalse(os.path.exists(os.path.join(self.tmp.name, ".remote_pending")))

    def test_pending_upload_keeps_newer_local_copy(self):
        name = "2026-12-31_demo_abc.json"
        _FakeHandler.files[name] = json.dumps(
            {"id": "abc", "name": "Demo", "completed_date": "2026-12-31", "x": 1}
        ).encode("utf-8")
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(store, "HISTORY_DIR", self.tmp.name):
            st = store.Store.__new__(store.Store)
            self.assertEqual(st.list_completed_exercises()[0]["x"], 1)
            # Save the same record with new data while uploads fail.
            _FakeHandler.fail_uploads = True
            path = store._write_history(
                {"id": "abc", "name": "Demo", "completed_date": "2026-12-31", "x": 2})
            self.assertEqual(os.path.basename(path), name)
            # A pull must not overwrite the newer local copy with the old bucket copy.
            store._REMOTE_SYNC["dir"] = None
            self.assertEqual(st.list_completed_exercises()[0]["x"], 2)
            # The upload is retried on the next pull when the bucket works.
            _FakeHandler.fail_uploads = False
            store._REMOTE_SYNC["dir"] = None
            st.list_completed_exercises()
            remote = json.loads(_FakeHandler.files[name].decode("utf-8"))
            self.assertEqual(remote["x"], 2)

    def test_deleted_exercise_does_not_come_back_on_next_pull(self):
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(store, "HISTORY_DIR", self.tmp.name):
            path = store._write_history({"id": "abc", "name": "Demo",
                                         "completed_date": "2026-12-31"})
            name = os.path.basename(path)
            self.assertIn(name, _FakeHandler.files)
            _FakeHandler.fail_deletes = True
            st = store.Store.__new__(store.Store)
            self.assertTrue(st.delete_completed_exercise("abc"))
            # Local file is gone, the bucket delete failed and is queued.
            self.assertFalse(os.path.exists(path))
            self.assertIn(name, _FakeHandler.files)
            pending = os.path.join(self.tmp.name, ".remote_pending")
            with open(pending, encoding="utf-8") as f:
                self.assertEqual(json.load(f)[name]["op"], "delete")
            # Next pull must not bring the exercise back and must retry the delete.
            before = _FakeHandler.delete_attempts
            store._REMOTE_SYNC["dir"] = None
            self.assertEqual(st.list_completed_exercises(), [])
            self.assertFalse(os.path.exists(path))
            self.assertGreater(_FakeHandler.delete_attempts, before)
            # When the bucket works again, the next pull removes the remote copy.
            _FakeHandler.fail_deletes = False
            store._REMOTE_SYNC["dir"] = None
            self.assertEqual(st.list_completed_exercises(), [])
            self.assertNotIn(name, _FakeHandler.files)
            self.assertFalse(os.path.exists(pending))

    def test_history_sync_skips_decks_file(self):
        _FakeHandler.files["decks.json"] = b'{"decks": []}'
        dest = tempfile.TemporaryDirectory()
        try:
            with mock.patch.dict(os.environ, self.env, clear=True):
                res = remote_store.sync_down(dest.name)
            self.assertEqual(res["downloaded"], 0)
            self.assertFalse(os.path.exists(os.path.join(dest.name, "decks.json")))
        finally:
            dest.cleanup()

    def test_pull_decks_copies_bucket_file_and_skips_bad_data(self):
        target = os.path.join(self.tmp.name, "decks.json")
        with mock.patch.dict(os.environ, self.env, clear=True):
            # No bucket file yet: the local file stays absent.
            self.assertFalse(remote_store.pull_decks(target))
            self.assertFalse(os.path.exists(target))
            # A remote file is copied.
            _FakeHandler.files["decks.json"] = json.dumps(
                {"decks": [{"id": "r1", "name": "Remote"}]}).encode("utf-8")
            self.assertTrue(remote_store.pull_decks(target))
            with open(target, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["decks"][0]["id"], "r1")
            # Same content again: no change.
            self.assertFalse(remote_store.pull_decks(target))
            # Bad remote data is ignored and the local file stays.
            _FakeHandler.files["decks.json"] = b"not json"
            self.assertFalse(remote_store.pull_decks(target))
            with open(target, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["decks"][0]["id"], "r1")

    def test_deck_changes_push_decks_file(self):
        decks_path = os.path.join(self.tmp.name, "decks.json")
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(store, "FILE", decks_path), \
                mock.patch.object(store, "DATA_DIR", self.tmp.name):
            st = store.Store.__new__(store.Store)
            st.doc = {"decks": []}
            d = st.create_deck("First", [], [], {})
            self.assertIn("decks.json", _FakeHandler.files)
            remote = json.loads(_FakeHandler.files["decks.json"].decode("utf-8"))
            self.assertEqual([x["name"] for x in remote["decks"]], ["First"])
            st.update_deck(d["id"], name="Renamed")
            remote = json.loads(_FakeHandler.files["decks.json"].decode("utf-8"))
            self.assertEqual(remote["decks"][0]["name"], "Renamed")
            self.assertTrue(st.delete_deck(d["id"]))
            remote = json.loads(_FakeHandler.files["decks.json"].decode("utf-8"))
            self.assertEqual(remote["decks"], [])

    def test_server_start_pulls_decks_before_serving(self):
        import server
        remote_doc = {"decks": [{"id": "r1", "name": "Remote Deck", "slides": [],
                                 "injects": [], "meta": {},
                                 "created": "2026-12-31T00:00:00",
                                 "updated": "2026-12-31T00:00:00"}]}
        _FakeHandler.files["decks.json"] = json.dumps(remote_doc).encode("utf-8")
        decks_path = os.path.join(self.tmp.name, "decks.json")
        captured = []
        real_server = server.ThreadingHTTPServer

        def make_httpd(addr, handler):
            httpd = real_server(("127.0.0.1", 0), handler)
            captured.append(httpd)
            return httpd

        old_doc = server.store.doc
        env = dict(self.env)
        env.pop("LANGUAGETOOL_URL", None)
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(store, "FILE", decks_path), \
                mock.patch.object(store, "DATA_DIR", self.tmp.name), \
                mock.patch.object(store, "HISTORY_DIR", os.path.join(self.tmp.name, "history")), \
                mock.patch.object(server, "ThreadingHTTPServer", make_httpd), \
                mock.patch.object(sys, "argv", ["server.py", "--port", "0"]):
            thread = threading.Thread(target=server.main, daemon=True)
            thread.start()
            deadline = time.time() + 5
            while not captured and time.time() < deadline:
                time.sleep(0.02)
            self.assertTrue(captured, "server did not start")
            try:
                # The pull is done before the server takes requests.
                self.assertTrue(os.path.isfile(decks_path))
                with open(decks_path, encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["decks"][0]["id"], "r1")
                self.assertEqual([d["id"] for d in server.store.list_decks()], ["r1"])
            finally:
                server.store.doc = old_doc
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

    def test_http_400_no_such_key_treated_as_missing(self):
        import io
        import urllib.error

        def fake_400_missing(*args, **kwargs):
            body = json.dumps({
                "statusCode": "404",
                "error": "not_found",
                "message": "Object not found",
                "code": "NoSuchKey",
            }).encode("utf-8")
            raise urllib.error.HTTPError("http://fake", 400, "Bad Request", {}, io.BytesIO(body))

        def fake_400_other(*args, **kwargs):
            body = json.dumps({"statusCode": "400", "error": "invalid", "message": "Bad"}).encode("utf-8")
            raise urllib.error.HTTPError("http://fake", 400, "Bad Request", {}, io.BytesIO(body))

        path = os.path.join(self.tmp.name, "missing_sidecars.json")
        decks_path = os.path.join(self.tmp.name, "decks.json")
        with mock.patch.dict(os.environ, self.env, clear=True):
            with mock.patch.object(remote_store, "_request", side_effect=fake_400_missing):
                self.assertFalse(remote_store.delete_related(path))
                self.assertFalse(remote_store.pull_decks(decks_path))
                self.assertEqual(remote_store._read_pending(self.tmp.name), {})

            with mock.patch.object(remote_store, "_request", side_effect=fake_400_other):
                self.assertFalse(remote_store.delete_related(path))
                pending = remote_store._read_pending(self.tmp.name)
                self.assertIn("missing_sidecars.json", pending)
                self.assertEqual(pending["missing_sidecars.json"]["op"], "delete")


if __name__ == "__main__":
    unittest.main(verbosity=2)
