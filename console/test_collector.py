"""Run against the produced status script with no real connection, machine or database."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch, Mock

CODE = None
VALID = {"version": "0.3.1-categorie.1", "sha256": "f"*64}


class Status(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if CODE is None:
            raise unittest.SkipTest("Pass the generated status script to test_collector.py")

    def read(self, release=VALID, **diff):
        data = {"power":"on", "thermal":{"ready":True, "fault":None, "temperature_c":None},
                "cameras":[{"active_test":False, "connected":True}], **diff}
        def contents(*args, **kwargs):
            if release is None:
                raise FileNotFoundError()
            return json.dumps(release)

        log = io.StringIO()
        with contextlib.ExitStack() as stack:
            for name, value in (("read_bytes", b"deadbeef"), ("read_text", None), ("is_symlink", False),
                                ("is_file", True), ("stat", Mock(st_size=128))):
                method = stack.enter_context(patch.object(Path, name, return_value=value))
                if name == "read_text":
                    method.side_effect = contents
            stack.enter_context(patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(data).encode())))
            git = stack.enter_context(patch("subprocess.run", side_effect=[
                subprocess.CompletedProcess([],0,"abcdef0"), subprocess.CompletedProcess([],0,"M")]))
            stack.enter_context(contextlib.redirect_stdout(log))
            exec(CODE, {})
        return json.loads(log.getvalue()), git.call_count

    def test_release(self):
        row, commands = self.read()
        self.assertEqual((row["versionPaquet"],row["etat"],commands), (VALID["version"],"PRET",0))

    def test_legacy_or_malformed(self):
        for release in (None, {}, [], {"version":None}, {**VALID, "sha256":"abc"},
                        {**VALID, "version":"0.3.1\n"}, {**VALID, "version":"1.0.0-"+"x"*81}):
            row, commands = self.read(release)
            self.assertEqual((row["versionPaquet"], row["revision"], row["modifie"], commands),
                             (None, "abcdef0", True, 2))

    def test_warning(self):
        for diff in ({"sync_problem_camera_slots":[1]}, {"sharepoint_configured":False},
                     {"cameras":[]}, {"cameras":[{"connected":True,"active_test":None,"health":"fault"}]}):
            self.assertEqual(self.read(**diff)[0]["etat"],"AVERTISSEMENT")
        self.assertEqual(self.read(pending_uploads=2)[0]["etat"],"PRET")

    def test_priority(self):
        for diff, expected in (({"power":"off"}, "MAINTENANCE"),
                               ({"thermal":{"fault":"fixture","temperature_c":None}}, "ERREUR"),
                               ({"cameras":[{"active_test":True,"connected":True}]}, "EN_COURS")):
            self.assertEqual(self.read(sync_problem_camera_slots=[1], **diff)[0]["etat"], expected)


if __name__ == "__main__":
    CODE = Path(sys.argv.pop(1)).read_text(encoding="utf-8")
    unittest.main()
