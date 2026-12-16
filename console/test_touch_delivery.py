"""Offline distribution tests. No connections or control commands."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, call
import deploy_touch as ui
import deploy_energy as previous


def status():
    return dict(power="on", energy=dict(mode="sleep",standby=True), tests=[],
                cameras=[dict(health="available",connected=True) for _ in range(8)],
                pending_uploads=0, kit_preparations=[])


class Kiosk(unittest.TestCase):
    def test_normal_and_recovery_launch(self):
        for origin in (b"http://127.0.0.1:8765", b"http://127.0.0.1:8766"):
            for suffix in (b"",b"/"):
                for sep in (b"\0",b" "):
                    argv = sep.join([b"chromium",b"--kiosk",b"--disable-sync",origin+suffix])
                    self.assertTrue(ui.kiosk_arguments(argv+b"\0"))

    def test_ignore_unrelated_windows_and_helpers(self):
        for argv in [b"chromium http://127.0.0.1:8765",
                     b"chromium --kiosk --type=renderer http://127.0.0.1:8766/",
                     b"chromium --kiosk http://127.0.0.1:8766/admin",
                     b"chromium --kiosk http://127.0.0.1:87650/",
                     b"chromium --kiosk http://127.0.0.1:8765/ http://example.invalid",
                     b"chromium --kiosk https://example.invalid/"]:
            self.assertFalse(ui.kiosk_arguments(argv))


class Delivery(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        base = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.folder = base/"touch-update"
        self.folder.mkdir()
        self.previous = base/"energy-update"
        self.previous.mkdir()
        self.receipt = self.previous/"result.json"
        self.package = b"PK\x03\x04\x00\xff"
        digest = sha256(self.package).hexdigest()
        self.manifest = dict(sha256=digest, taille=len(self.package), version=ui.VERSION)
        (self.folder/"manifest.json").write_text(json.dumps(self.manifest))
        (self.folder/"console.zip").write_bytes(self.package)
        (self.folder/"expires").write_text("9999999999")
        self.base = dict(version=ui.BASE,sha256=ui.BASE_SHA,etat="PRET",
                         confiance=True,disponiblePourRedemarrer=True)
        self.verdict = dict(sha256=digest, essais=[dict(ok=True)]*5)
        stack.enter_context(patch.object(ui,"DIGEST",digest))
        self.agent = stack.enter_context(patch.object(ui,"agent"))
        self.quiet = stack.enter_context(patch.object(ui,"quiet",return_value=True))
        self.refresh = stack.enter_context(patch.object(ui,"refresh",return_value="KIOSK_STARTED"))
        self.receipt.write_text(json.dumps(dict(self.base,state="INSTALLED")))

    def test_idle_only(self):
        self.assertTrue(ui.idle(status()))
        for change in (dict(tests=[{"state":"running"}]),dict(pending_uploads=1),
                       dict(kit_preparations=[{}]),dict(temperature_alerts=[{}]),
                       dict(ui_selected_camera=1),dict(sync_problem_camera_slots=[1]),
                       dict(shutdown_confirmation_required=True),dict(power="off"),
                       dict(energy={}),dict(energy=dict(mode="sleep",standby=True,wake_requested=True)),
                       dict(thermal={"fault":"demo"}),dict(cameras=[])):
            self.assertFalse(ui.idle({**status(),**change}))
        for key,value in (("active_test","busy"),("health","running"),("connected",False)):
            s=status()
            s["cameras"][-1][key]=value
            self.assertFalse(ui.idle(s))

    def test_previous_pending_or_failed(self):
        self.receipt.write_text('{"state":"ERROR"}')
        self.assertEqual(ui.run(self.folder),"CHECK_BASE")
        self.receipt.unlink()
        self.assertEqual(ui.run(self.folder),"WAITING_BASE")
        self.agent.assert_not_called()

    def test_version_or_activity(self):
        for change in (dict(sha256="other"),dict(etat="EN_ANALYSE"),dict(preparee="x"),dict(echec="x")):
            self.agent.return_value = {**self.base,**change}
            self.assertEqual(ui.run(self.folder),"WAITING_IDLE")
        self.assertTrue(all(c==call("etat") for c in self.agent.call_args_list))

    def test_check_is_readonly(self):
        self.agent.return_value = self.base
        self.assertEqual(ui.run(self.folder,check=True),"READY")
        self.agent.assert_called_once_with("etat")
        self.refresh.assert_not_called()

    def test_wakeup_during_qualification(self):
        self.agent.side_effect = [self.base,self.verdict,self.base]
        self.quiet.side_effect = [True,False]
        self.assertEqual(ui.run(self.folder),"WAITING_IDLE")
        self.refresh.assert_not_called()

    def test_rejection_and_rollback(self):
        for result,outcome in [({"resultat":"REFUSEE","reportable":True},"WAITING_IDLE"),
                               ({"resultat":"RETOUR_ARRIERE"},"CHECK_INSTALL")]:
            self.agent.side_effect = [self.base,self.verdict,self.base,result]
            self.assertEqual(ui.run(self.folder),outcome)
        self.refresh.assert_not_called()

    def test_delivery(self):
        self.agent.side_effect = [self.base,self.verdict,self.base,dict(self.manifest,resultat="INSTALLEE")]
        self.assertEqual(ui.run(self.folder),"INSTALLED_KIOSK_STARTED")
        self.assertEqual(self.agent.call_args_list,[call("etat"),call("qualifier",self.manifest,self.package),
                                                   call("etat"),call("installer",self.manifest,self.package)])
        self.refresh.assert_called_once_with()

    def test_changed_package(self):
        (self.folder/"console.zip").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            ui.run(self.folder)
        self.agent.assert_not_called()

    def test_binary_transport(self):
        # Stop at the transport boundary before any installation request.
        folder = self.previous
        (folder/"release.zip").write_bytes(self.package)
        (folder/"manifest.json").write_text(json.dumps(dict(self.manifest,versionBase=ui.BASE)))
        (folder/"job.json").write_text(json.dumps(dict(self.manifest,expires_at=9999999999,base_files={})))
        with patch.object(previous.runpy,"run_path",return_value={"identite":lambda:"demo"}), \
             patch.object(previous,"urlopen") as get, patch.object(previous.subprocess,"run") as process:
            get.return_value.__enter__.return_value.read.return_value = json.dumps(status())
            process.return_value.stdout = json.dumps(self.base)
            with self.assertRaisesRegex(ValueError,"qualification"):
                previous.run(folder)
            self.assertEqual(process.call_count,2)
            query,binary = process.call_args_list
            self.assertNotIn("--flux-paquet",query.args[0])
            self.assertEqual(binary.args[0][-1],"--flux-paquet")
            header,data = binary.kwargs["input"].split(b"\n",1)
            self.assertEqual(json.loads(header)["action"],"qualifier")
            self.assertEqual(data,self.package)


if __name__ == "__main__":
    unittest.main()
