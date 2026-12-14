"""Exercise the actual packaged uploader against a fake Graph and private files."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import threading
import time
from dama_lite import sharepoint as sp
from dama_lite import receipt


class Payload:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def iter_content(self, chunk_size):
        for start in range(0, len(self.value), chunk_size):
            yield self.value[start:start+chunk_size]


class Graph:
    def __init__(self):
        self.data = None
        self.puts = 0
        self.lose_reply = False
        self.corrupt = False
        self.name = "file.png"

    def __call__(self, method, url, **kwargs):
        if method == "PUT":
            self.puts += 1
            if self.data is not None:
                assert kwargs["match"] == str(self.puts-1)
            else:
                assert "conflictBehavior=fail" in url
            self.data = kwargs["data"]
            if self.lose_reply:
                raise TimeoutError
        if self.data is None:
            assert kwargs["optional"]
            return None
        if kwargs.get("stream"):
            return Payload(b"?" + self.data[1:] if self.corrupt else self.data)
        return {"id":"object","eTag":str(self.puts),"size":len(self.data),"file":{},
                "parentReference":{"id":"folder"},"name":self.name}


class Transport(unittest.TestCase):
    def setUp(self):
        self.graph = Graph()
        self.client = sp.SharePointClient(type("Config",(),{"drive_id":"drive"})())
        self.client._exchange = self.graph
        self.client._drive_verified = True

    def send(self, data=b"x"*131077):
        return self.client.upload("folder","file.png",data)

    def test_lost_reply_and_restart(self):
        self.graph.lose_reply = True
        with self.assertRaises(TimeoutError):
            self.send()
        self.graph.lose_reply = False
        self.assertEqual(self.send(),"existing")
        self.assertEqual(self.graph.puts,1)

    def test_conflict(self):
        self.send(b"abc")
        for value in (b"ABC",b"abcd"):
            with self.assertRaises(receipt.ReceiptError):
                self.send(value)
        self.assertEqual(self.graph.data,b"abc")

    def test_fail_closed(self):
        with patch.object(receipt,"BINARY_SHA","bad"):
            with self.assertRaises(receipt.ReceiptError):
                self.send()
        self.assertEqual(self.send(),"existing")

    def test_report_versions(self):
        self.graph.name = "kit_resultats_id_ast.pdf"
        for ch in [b"x",b"x",b"y"]:
            self.client.upload_kit_pdf("folder", self.graph.name, b"%PDF-"+ch*1024)
        self.assertEqual(self.graph.puts,2)

    def test_report_text(self):
        self.graph.name = "temperature_excursions.txt"
        self.assertEqual(self.client.upload_text("folder",self.graph.name,b"test"),"verified")

    def test_wrong_parent(self):
        with self.assertRaises(receipt.ReceiptError):
            self.client.upload("other","file.png",b"test")

    def test_stream_truncated(self):
        with self.assertRaises(receipt.ReceiptError):
            receipt.compare(b"abc",Payload(b"ab"))
        with self.assertRaises(receipt.ReceiptError):
            receipt.compare(b"abc",Payload(b"abcd"))

    def test_worker_keeps_unconfirmed_and_retries(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder)/"photo.png"
            file.write_bytes(b"abcd")
            event = threading.Event()
            seen=[]
            class Store:
                def due_uploads(self, limit):
                    return [dict(id="i",path=str(file),folder_id="folder",attempts=0,
                                 filename="file.png",byte_size=4)]
                def mark_uploaded(self, uid):
                    seen.append(("ok",file.exists()))
                    event.set()
                def mark_upload_failure(self,*params):
                    seen.append(("fail",file.exists()))
                    event.set()
            for corrupt in [True,False]:
                self.graph.corrupt = corrupt
                worker=sp.UploadWorker(Store(),self.client)
                event.clear()
                worker.start()
                self.assertTrue(event.wait(4))
                worker.stop()
                self.assertEqual(file.exists(),corrupt)
            self.assertEqual(self.graph.puts,1)
            self.assertEqual(seen,[("fail",True),("ok",True)])


if __name__=="__main__":
    unittest.main(verbosity=2)
