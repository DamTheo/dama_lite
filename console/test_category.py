"""Isolated API and SQLite tests for the packaged folder declaration."""
from http.client import HTTPConnection
from http.server import HTTPServer
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from dama_lite import dossier, receipt
from dama_lite.server import make_handler
from dama_lite.sharepoint import UploadWorker
from dama_lite.store import Store


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root)
        self.addCleanup(lambda: self.store._db.close())

    def test_api_round_trip(self):
        def start(slot, name, mode, position, **fields):
            return self.store.new_test(name, slot, "fake-"+name, None, mode, position, **fields)

        stub = SimpleNamespace(state="on", sessions=SimpleNamespace(new_test=Mock(side_effect=start)),
                               optics=SimpleNamespace(summary=lambda _: {"active_mode": "kit"}))
        server = HTTPServer(("127.0.0.1", 0), make_handler(stub))
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

        def post(data):
            conn = HTTPConnection(*server.server_address, timeout=3)
            try:
                conn.request("POST", "/api/tests", json.dumps(data), {"Content-Type": "application/json"})
                result = conn.getresponse()
                return result.status, json.loads(result.read())
            finally:
                conn.close()

        fields = {"camera": 1, "name": "A"}
        for extra in [{}]+[{"category": v} for v in (None, {}, [], "rd", True, "Routine", " routine")]:
            self.assertEqual(post({**fields, **extra})[0], 400)
        stub.sessions.new_test.assert_not_called()
        for index, value in enumerate(("routine", "recherche")):
            extra = dict(mode="kit", kit_slot=1, kit_population="unknown") if index else {}
            status, body = post({**fields, "name": str(index), "category": value, **extra})
            self.assertEqual(status, 201)
            item = body["test"]
            self.assertEqual(item["category"], value)
            self.assertEqual(self.store.next_sequence(item["id"]), 0)
            self.assertEqual(item["mode"], extra.get("mode", "rd"))
        self.assertEqual({t["category"] for t in self.store.tests()}, {"routine", "recherche"})
        for row in self.store.due_uploads():
            self.assertEqual(row["filename"], "categorie.json")
            raw = dossier.document(row["category"])
            self.assertEqual(len(raw), row["byte_size"])
            value, destination = {"fake-0": ("routine", "routine"), "fake-1": ("recherche", "rd")}[row["folder_id"]]
            self.assertEqual(json.loads(raw), {"schema_version": 1, "categorie": value, "destination": destination})

    def test_legacy_rows(self):
        old = self.store.new_test("old", 1, "fake", None)
        self.store._db.execute("ALTER TABLE tests DROP COLUMN category")
        self.store._db.close()
        self.store = Store(self.root)
        self.assertIsNone(self.store.test_by_id(old["id"])["category"])
        self.assertEqual(self.store.pending_uploads_count(), 0)

    def test_transaction(self):
        with patch("dama_lite.store.enqueue_category", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.store.new_test("fake", 1, "folder", None, category="routine")
        self.assertEqual(self.store.tests(), [])
        self.assertEqual(self.store.due_uploads(), [])

    def test_retry_after_reopen(self):
        self.store.new_test("fake", 1, "folder", None, category="recherche")
        for attempt in range(2):
            self.store._db.close()
            self.store = Store(self.root)
            client = Mock()
            worker = UploadWorker(self.store, client)
            worker._stop.wait = lambda _: worker._stop.set()
            if not attempt:
                client.upload_category.side_effect = TimeoutError()
            worker._loop()
            client.upload_category.assert_called_once_with("folder", "recherche")
            self.assertEqual(self.store.pending_uploads_count(), 1-attempt)
            if not attempt:
                self.assertEqual(self.store.due_uploads(), [])
                with self.store._db:
                    self.store._db.execute("UPDATE images SET retry_after=0")

    def test_do_not_replace_conflict(self):
        request = Mock(return_value={"name": "categorie.json", "size": 1, "id": "id",
                                     "parentReference": {"id": "folder"}, "file": {}, "eTag": "v1"})
        with self.assertRaises(receipt.ReceiptError):
            receipt.deliver(request, "drive", "folder", dossier.FILE, dossier.document("routine"), "application/json")
        self.assertEqual([c.args[0] for c in request.call_args_list], ["GET"])


if __name__ == "__main__":
    unittest.main()
