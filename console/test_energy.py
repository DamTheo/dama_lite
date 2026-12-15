"""Offline energy and command-owner tests. Never accesses hardware or the API."""
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock
import sys
import types

ROOT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).parent
BASE=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else ROOT
package=types.ModuleType("dama_lite")
package.__path__=[str(ROOT/"backend/dama_lite"),str(BASE/"backend/dama_lite")]
sys.modules["dama_lite"]=package
from dama_lite.energy import EnergyState, standby_saved, standby_inhibits, save_standby, SLEEP_S


class Clock:
    def __init__(self):self.now=0
    def __call__(self):return self.now


def status():
    return dict(power="on",
      thermal=dict(fault=None,temperature_c=37,heating_enabled=True,last_read_at=time.time()),
      heat_test=dict(active=True,phase="active",gateway_ready=True,request_pending=False,
                     last_record=dict(sample_fresh=True,fault=None)),
      cameras=[dict(configured=True,connected=True,health="available",active_test=None)]*8,
      tests=[],pending_uploads=0,kit_preparations=[],sharepoint_configured=True)


class Policy(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        self.clock=Clock()
        self.e=EnergyState(self.path,clock=self.clock)
        self.s=status()
        self.calls=[]
        self.h=Mock()
        self.h.stop.side_effect=lambda:self.calls.append("STOP")
        def start(**kw):
            save_standby(self.path,False)
            self.calls.append("START")
        self.h.start.side_effect=start
    def tearDown(self):self.temp.cleanup()
    def tick(self,dt=0,protected=False,event="poll"):
        # A long simulated interval includes normal UI heartbeats and ticks.
        if event == "poll":
            while dt > 15:
                self.tick(15,protected=protected)
                dt -= 15
        self.clock.now+=dt
        if event:self.e.activity(event)
        self.s["thermal"]["last_read_at"]=time.time()
        self.e.tick(self.s,protected,self.h)
    def off(self):
        self.s["heat_test"].update(active=False,phase="inactive",request_pending=False)
        self.s["thermal"]["heating_enabled"]=False
    def asleep(self):
        self.tick();self.tick(SLEEP_S)
        self.assertEqual(self.calls,["STOP"])
        self.assertEqual(self.e.mode,"stopping")
        self.off();self.tick()
        self.assertEqual(self.e.mode,"sleep")

    def test_exact_four_hours_and_user_reset(self):
        self.tick();self.tick(SLEEP_S-1)
        self.assertEqual(self.calls,[])
        self.tick(event="input");self.tick(SLEEP_S-1)
        self.assertEqual(self.calls,[])
        self.tick(1)
        self.assertEqual(self.calls,["STOP"])
        self.assertTrue(standby_saved(self.path))

    def test_confirm_off_then_single_wake_and_confirm_on(self):
        self.asleep()
        self.tick(999)
        self.assertEqual(self.calls,["STOP"])
        self.e.activity("wake");self.e.activity("wake");self.tick()
        self.assertEqual(self.calls,["STOP","START"])
        self.assertFalse(standby_saved(self.path))
        self.assertEqual(self.e.mode,"waking")
        self.s["heat_test"].update(active=True,phase="activating",request_pending=True)
        self.s["thermal"]["heating_enabled"]=True
        self.tick()
        self.assertEqual(self.e.mode,"waking")
        self.s["heat_test"].update(phase="active",request_pending=False)
        self.tick()
        self.assertEqual(self.e.mode,"awake")
        self.assertEqual(self.calls,["STOP","START"])

    def test_no_sleep_during_work_or_reservation(self):
        for kind in ("tests","kit_preparations","pending_uploads","camera","reserve","selected"):
            with self.subTest(kind=kind):
                self.setUp()
                if kind=="tests":self.s["tests"]=[dict(state="running")]
                elif kind=="camera":self.s["cameras"]=[dict(configured=True,connected=True,health="running",active_test="x")]
                elif kind=="selected":self.s["ui_selected_camera"]=1
                elif kind=="reserve":pass
                else:self.s[kind]=[1] if kind=="kit_preparations" else 1
                self.tick(protected=kind=="reserve")
                self.tick(10*SLEEP_S,protected=kind=="reserve")
                self.assertEqual(self.calls,[])
                self.s=status();self.tick()
                self.tick(SLEEP_S-1);self.assertEqual(self.calls,[])
                self.tick(1);self.assertEqual(self.calls,["STOP"])
                self.tearDown()

    def test_lost_browser_never_infers_idle(self):
        self.tick()
        self.tick(SLEEP_S,event=None)
        self.assertEqual(self.calls,[])
        self.tick();self.tick(SLEEP_S-1)
        self.assertEqual(self.calls,[])
        self.tick(1);self.assertEqual(self.calls,["STOP"])

    def test_wake_during_stop_waits_for_confirmation(self):
        self.tick();self.tick(SLEEP_S)
        self.s["heat_test"]["request_pending"]=True
        self.e.activity("wake");self.tick()
        self.assertEqual(self.calls,["STOP"])
        self.off();self.tick()
        self.assertEqual(self.calls,["STOP","START"])

    def test_manual_off_cancels_pending_wake_and_stays_off(self):
        self.asleep();self.e.activity("wake")
        self.e.manual(False)
        self.tick()
        self.assertEqual(self.calls,["STOP"])
        self.assertFalse(self.e.standby)
        self.tick(SLEEP_S-1)
        self.assertEqual(self.calls,["STOP"])
        self.tick(1)
        self.assertEqual(self.e.mode,"sleep")
        self.assertEqual(self.calls,["STOP"])

    def test_manual_on_abandons_sleep(self):
        self.asleep()
        self.e.manual(True)
        self.assertFalse(standby_saved(self.path))
        self.assertEqual(self.e.mode,"awake")

    def test_faults_prevent_automatic_restart(self):
        for where,key,value in [("thermal","fault","SENSOR"),
                                ("thermal","cpu_warning",True),
                                ("thermal","cooldown_active",True),
                                ("heat_test","phase","failed"),
                                ("heat_test","gateway_ready",False)]:
            with self.subTest(key=key):
                self.setUp();self.asleep()
                self.s[where][key]=value
                self.e.activity("wake");self.tick();self.tick(60)
                self.assertEqual(self.calls,["STOP"])
                self.assertEqual(self.e.mode,"error")
                self.assertTrue(standby_saved(self.path))
                self.tearDown()

    def test_preflight_refusal_preserves_sleep_no_retry(self):
        self.asleep()
        self.h.start.side_effect=ValueError("sensor")
        self.tick(event="wake")
        self.assertEqual(self.h.start.call_count,1)
        for _ in range(10):self.tick(10)
        self.assertEqual(self.h.start.call_count,1)
        self.assertTrue(standby_saved(self.path))

    def test_reboot_sleep_then_gesture_and_corrupt_state(self):
        self.asleep()
        self.e=EnergyState(self.path,clock=self.clock)
        self.tick()
        self.assertEqual(self.e.mode,"sleep")
        self.assertEqual(self.calls,["STOP"])
        self.tick(event="wake")
        self.assertEqual(self.calls,["STOP","START"])
        (self.path/"energy-state.json").write_text("bad")
        self.assertTrue(standby_inhibits(self.path))
        new=EnergyState(self.path)
        self.assertIsNotNone(new.error)

    def test_stale_or_unknown_sensor_blocks_sleep(self):
        self.s["thermal"]["last_read_at"]=time.time()-30
        self.assertFalse(self.e.safe_status(self.s))
        self.s["thermal"]["last_read_at"]=float("nan")
        self.assertFalse(self.e.safe_status(self.s))
        self.s["thermal"]["last_read_at"]=time.time()
        self.s["heat_test"]["last_record"]["sample_fresh"]=False
        self.assertFalse(self.e.safe_status(self.s))

    def test_commands_not_repeated_while_pending(self):
        self.tick();self.tick(SLEEP_S)
        for _ in range(10):self.tick(1)
        self.assertEqual(self.calls,["STOP"])
        self.s["heat_test"]["transition_error"]="timeout"
        self.tick()
        self.assertEqual(self.e.mode,"error")
        self.assertEqual(self.calls,["STOP"])

class ExistingOwner(unittest.TestCase):
    def test_start_keeps_existing_preflight_and_marker_on_refusal(self):
        from dama_lite import heat_panel as module
        with tempfile.TemporaryDirectory() as work:
            cfg=types.SimpleNamespace(state_dir=Path(work),relay_gpio=21,relay_active_high=True)
            panel=module.HeatTestPanel(cfg)
            panel.snapshot=lambda:dict(active=False,request_pending=False)
            panel._request=Mock()
            save_standby(cfg.state_dir,True)
            with patch.object(module,"_path_ready",return_value=True), \
                 patch.object(module,"hardware_approved",return_value=True), \
                 patch.object(module,"validate_staging"), \
                 patch.object(module,"safe_preflight",side_effect=ValueError("SENSOR")) as preflight:
                with self.assertRaises(Exception):panel.start(machine_power="on",running_tests=[])
                self.assertTrue(standby_saved(cfg.state_dir))
                panel._request.assert_not_called()
                preflight.assert_called_once()
            with patch.object(module,"_path_ready",return_value=True), \
                 patch.object(module,"hardware_approved",return_value=True), \
                 patch.object(module,"validate_staging"), \
                 patch.object(module,"safe_preflight") as preflight:
                panel.start(machine_power="on",running_tests=[])
                panel._request.assert_called_once_with("START")
                self.assertFalse(standby_saved(cfg.state_dir))
                preflight.assert_called_once()

    def test_pending_or_standby_blocks_new_acquisition(self):
        from dama_lite.thermal_view import ExternalHeatingThermal
        base=Mock()
        base.snapshot.return_value=dict(fault=None,temperature_c=37,last_read_at=time.time())
        heat=Mock()
        for flags in [dict(request_pending=True),dict(standby_requested=True)]:
            heat.snapshot.return_value=dict(active=True,last_record=dict(sample_fresh=True,temperature_c=37),**flags)
            self.assertFalse(ExternalHeatingThermal(base,heat,35).snapshot()["ready"])

    def test_sleep_at_boot_constructs_no_relay(self):
        from dama_lite import heating_manual as module
        with tempfile.TemporaryDirectory() as work:
            cfg=types.SimpleNamespace(state_dir=Path(work))
            save_standby(cfg.state_dir,True)
            for arg in ["--preflight","--run"]:
                with patch.object(module.Config,"load",return_value=cfg), \
                     patch.object(module,"perform") as perform, \
                     patch.object(module,"safe_preflight") as preflight, \
                     patch.object(sys,"argv",["heater",arg,"--config","dummy"]):
                    module.main()
                    preflight.assert_not_called()
                    perform.assert_not_called()

    def test_session_guard_covers_reservation_and_serializes_stop(self):
        from dama_lite.sessions import SessionManager
        session=SessionManager.__new__(SessionManager)
        session._lock=threading.RLock()
        session._stop=threading.Event()
        session.store=Mock()
        session.store.running.return_value=[]
        for field in ("_busy","_busy_cameras","_reserving_slots","_reserving_names","_kit_preparations"):
            setattr(session,field,set())
        for field in ("_busy","_busy_cameras","_reserving_slots","_reserving_names","_kit_preparations"):
            getattr(session,field).add(1)
            with session.energy_guard() as blocked:self.assertTrue(blocked)
            getattr(session,field).clear()
        acquired=threading.Event()
        def reserve():
            with session._lock:
                session._reserving_slots.add(1)
                acquired.set()
        with session.energy_guard() as blocked:
            self.assertFalse(blocked)
            worker=threading.Thread(target=reserve)
            worker.start()
            self.assertFalse(acquired.wait(.05))
        worker.join(timeout=1)
        self.assertTrue(acquired.is_set())


    def test_service_keeps_manual_stop_and_automatic_wake_on_same_owner(self):
        from dama_lite.service import DamaLiteService
        with tempfile.TemporaryDirectory() as work:
            service=DamaLiteService.__new__(DamaLiteService)
            service._lock=threading.RLock()
            service._closing=False
            service.state="on"
            service.store=Mock()
            service.store.running.return_value=[]
            service.heat_panel=Mock()
            service.energy=EnergyState(Path(work))
            service.start_heat_test()
            service.heat_panel.start.assert_called_once_with(machine_power="on",running_tests=[])
            save_standby(Path(work),True)
            service.energy.standby=True
            service.energy.wake_requested=True
            service.stop_heat_test()
            service.heat_panel.stop.assert_called_once_with()
            self.assertFalse(service.energy.wake_requested)
            self.assertFalse(standby_saved(Path(work)))

    @unittest.skipUnless(sys.platform == "linux", "The production HTTP server uses Linux fcntl")
    def test_activity_endpoint_validation(self):
        from dama_lite.server import make_handler
        from http.server import ThreadingHTTPServer
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError
        with tempfile.TemporaryDirectory() as work:
            service=types.SimpleNamespace(cfg=types.SimpleNamespace(port=0))
            energy=EnergyState(Path(work))
            def event(value):
                energy.activity(value)
                return energy.snapshot()
            service.user_activity=Mock(side_effect=event)
            server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(service))
            service.cfg.port=server.server_port
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            base="http://127.0.0.1:"+str(server.server_port)
            def post(body,expected,origin=None):
                req=Request(base+"/api/activity",data=json.dumps(body).encode(),headers={
                    "Content-Type":"application/json","Origin":origin or base})
                try:
                    with urlopen(req,timeout=3) as reply:self.assertEqual(reply.status,expected)
                except HTTPError as exc:self.assertEqual(exc.code,expected)
            try:
                for value in ("poll","input","wake"):post(dict(event=value),200)
                before=service.user_activity.call_count
                post(dict(event="wake",temperature=37),400)
                post(dict(event="wake"),403,origin="https://unrelated.invalid")
                self.assertEqual(service.user_activity.call_count,before)
                post(dict(event="bad"),400)
            finally:
                server.shutdown()
                server.server_close()
                worker.join(timeout=3)


    def test_service_worker_holds_acquisition_guard_until_stop(self):
        from dama_lite.service import DamaLiteService
        from dama_lite.sessions import SessionManager
        with tempfile.TemporaryDirectory() as work:
            for reserved in (False,True):
                service=DamaLiteService.__new__(DamaLiteService)
                service._lock=threading.RLock()
                service._closing=False
                service.state="on"
                service._energy_stop=Mock()
                service._energy_stop.wait.side_effect=[False,True]
                clock=Clock()
                service.energy=EnergyState(Path(work),clock=clock)
                clock.now=SLEEP_S
                service.energy.quiet=0
                service.energy.seen=SLEEP_S
                service.energy.last=0
                service.snapshot=lambda:status()
                service.cameras=Mock()
                service.cameras.calibration_active.return_value=False
                session=SessionManager.__new__(SessionManager)
                session._lock=threading.RLock()
                session._stop=threading.Event()
                session.store=Mock()
                session.store.running.return_value=[]
                for name in ("_busy","_busy_cameras","_reserving_slots","_reserving_names","_kit_preparations"):
                    setattr(session,name,set())
                if reserved:session._reserving_slots.add(1)
                service.sessions=session
                service.heat_panel=Mock()
                def stop():
                    self.assertTrue(session._lock._is_owned())
                    self.assertTrue(service._lock._is_owned())
                service.heat_panel.stop.side_effect=stop
                service._energy_loop()
                self.assertEqual(service.heat_panel.stop.call_count,0 if reserved else 1)
                self.assertIsNone(service.energy.error)
                save_standby(Path(work),False)

if __name__=="__main__":
    unittest.main(argv=[sys.argv[0]],verbosity=2)
