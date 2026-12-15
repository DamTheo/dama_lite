"""Build the energy update against the exact deployed eco.1 release.

Only the existing service and thermal command owner are changed. This builder
runs before signing. It is never executed inside the instrument's runtime.
"""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import sys
import json
import time
from build_category import edit, local

PINS = {
 "service.py":"b88662992e36b52db7d581233197b7403c33e3ceaa9e99b86d8091663e7a4bb2", "server.py": "355ec028f8fb2cc4c574e5a452621446f3cce36898ea811a41b1590f1ef6a9cc",
 "sessions.py":"823d9d39e536060deccd702f0293f026ca3cc0a06a6200ad6622c25d51d4e75c",
 "heat_panel.py":"f6b5f66f63bf5bcc89fa7e89d2b97245e279afb637ddeb5cfdf50d872da1c20f",
 "heating_manual.py":"615e35b97d245db2f064219096265ef0942a905086ef9edd041ada83e5907e4f", "thermal_view.py":"0d3f952a0e9a2f2439adc0bbe99c1a637230e209e2aacf10e768de2a8ba85cc7",
 "index.html":"1ab4bdaf3336b385b59bbc5f4cbf0811b65dfb450f160ae32c9f79636eeed3a7",
 "assets/console-48c079635d5fd1.js":"48c079635d5fd1280383b4ae5d61a0790865940897aedcecc753245129e82353",
 "assets/console-d0d5d6efbffb27.css":"d0d5d6efbffb27d8fd0f7c2fe00018a90160249c765669d51c560c1f73ce428a",
 "damocles-logo.svg":"9ab18b9a9a85c7bec3bc241e0198a3ed47b4de156d215d0b4e10dd4a5f99b464",
}
METHODS = '''
    def user_activity(self, event: str) -> dict:
        with self._lock:
            if self._closing or self.state != "on":
                raise ValueError("Incubateur indisponible.")
            self.energy.activity(event)
            return self.energy.snapshot()

    def energy_snapshot(self) -> dict:
        with self._lock:
            return self.energy.snapshot()

    def _energy_loop(self) -> None:
        while not self._energy_stop.wait(1.0):
            try:
                # The same lock covers reservations, queued photos, and test
                # creation. An acquisition cannot slip between check and STOP.
                with self._lock, self.sessions.energy_guard() as acquisition:
                    if self._closing or self.state != "on":
                        continue
                    status = self.snapshot()
                    protected = acquisition or self.cameras.calibration_active()
                    self.energy.tick(status, protected, self.heat_panel)
            except Exception:
                LOG.exception("Gestion de veille suspendue")
                with self._lock:
                    self.energy.quiet = None
                    self.energy.error = "Gestion de veille indisponible. Vérifier la commande manuelle."
                    self.energy.mode = "error"

'''
GUARD = '''
    @contextmanager
    def energy_guard(self):
        with self._lock:
            yield bool(self._stop.is_set() or self.store.running()
                       or self._busy or self._busy_cameras
                       or self._reserving_slots or self._reserving_names
                       or self._kit_preparations)

'''

def prepare(base, out):
    payload = {}
    def read(name):
        prefix = "backend/dama_lite/" if name.endswith(".py") else "ui/dist/"
        data = (base/prefix/name).read_bytes()
        if sha256(data).hexdigest() != PINS[name]:
            raise ValueError("Baseline differs for "+name)
        return data.decode("utf-8")
    def put(name, data):
        payload["backend/dama_lite/"+name] = data
    put("energy.py",local("energy.py"))
    put("service.py",edit(read("service.py"),
        ("from .heat_panel import HeatTestPanel","from .heat_panel import HeatTestPanel\nfrom .energy import EnergyState"),
        ("        self._shutdown_confirmation_required = False\n\n    def start",
         "        self._shutdown_confirmation_required = False\n"
         "        self.energy = EnergyState(cfg.state_dir)\n"
         "        self._energy_stop = threading.Event()\n"
         "        self._energy_thread = None\n\n    def start"),
        ('        self.state = "on"\n', '        self.state = "on"\n'
         '        self._energy_thread = threading.Thread(target=self._energy_loop, name="energy", daemon=True)\n'
         '        self._energy_thread.start()\n'),
        ("    def select_ui_camera(", METHODS+"    def select_ui_camera("),
        ("            return self.heat_panel.start(", "            result = self.heat_panel.start("),
        ("                running_tests=self.store.running(),\n            )",
         "                running_tests=self.store.running(),\n            )\n"
         "            self.energy.manual(True)\n            return result"),
        ("        return self.heat_panel.stop()", "        with self._lock:\n"
         "            result = self.heat_panel.stop()\n"
         "            self.energy.manual(False)\n            return result"),
        ('            "heat_test": self.heat_panel.snapshot(),',
         '            "heat_test": self.heat_panel.snapshot(),\n'
         '            "energy": self.energy_snapshot(),'),
        ('    def stop(self) -> None:\n        with self._lock:',
         '    def stop(self) -> None:\n        self._energy_stop.set()\n'
         '        if self._energy_thread:\n            self._energy_thread.join(timeout=8)\n'
         '        with self._lock:')))
    put("sessions.py",edit(read("sessions.py"),
        ("import threading","from contextlib import contextmanager\nimport threading"),
        ("    def kit_preparations(",GUARD+"    def kit_preparations(")))
    put("server.py",edit(read("server.py"),
        ('                wifi_action = re.fullmatch(', '''                if path == "/api/activity":
                    if set(body) != {"event"} or type(body["event"]) is not str:
                        raise ValueError("Événement d'activité requis.")
                    self._json(200, service.user_activity(body["event"]))
                    return
                wifi_action = re.fullmatch('''),
        ('or self.path.startswith("/api/selection")',
         'or self.path.startswith("/api/selection")\n'
         '                    or self.path.startswith("/api/activity")')))
    put("heat_panel.py",edit(read("heat_panel.py"),
        ("from .config import Config", "from .config import Config\nfrom .energy import standby_inhibits, save_standby"),
        ('                "gateway_ready": _path_ready(),',
         '                "standby_requested": standby_inhibits(self.cfg.state_dir),\n'
         '                "gateway_ready": _path_ready(),'),
        ('        self._request("START")', '''        sleeping = standby_inhibits(self.cfg.state_dir)
        if sleeping:
            save_standby(self.cfg.state_dir, False)
        try:
            self._request("START")
        except Exception:
            if sleeping:
                save_standby(self.cfg.state_dir, True)
            raise''')))
    put("thermal_view.py",edit(read("thermal_view.py"),
        ('            fresh and not fault', '            fresh and not fault\n'
         '            and not heater.get("request_pending") and not heater.get("standby_requested")')))
    put("heating_manual.py",edit(read("heating_manual.py"),
        ("    cfg = Config.load(args.config)", '''    cfg = Config.load(args.config)
    from .energy import standby_inhibits
    if standby_inhibits(cfg.state_dir):
        LOG.info("Veille conservee apres redemarrage, chauffe OFF")
        return''')))
    jsname = next(k for k in PINS if k.endswith(".js"))
    js=read(jsname)
    start=js.index("// Timers are intentionally independent")
    end=js.index("  function duration(ts)",start)
    js=edit(js,(js[start:end],local("idle.js")+"\n"))
    html=read("index.html")
    for previous, body in [(jsname, js),
                          (next(k for k in PINS if k.endswith(".css")),read(next(k for k in PINS if k.endswith(".css"))))]:
        target="assets/console-"+sha256(body.encode()).hexdigest()[:14]+Path(previous).suffix
        html=edit(html,(previous,target))
        payload["dist/"+target]=body
    payload["dist/index.html"]=html
    payload["dist/damocles-logo.svg"]=read("damocles-logo.svg")
    out.mkdir(parents=True,exist_ok=True)
    with ZipFile(out/"release.zip","w") as archive:
        for name, body in sorted(payload.items()):
            if name.endswith(".py"):
                compile(body,name,"exec")
            info=ZipInfo(name)
            info.create_system=3
            info.external_attr=0o100644<<16
            archive.writestr(info,body.encode(),compress_type=ZIP_DEFLATED,compresslevel=9)
            target=out/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(body.encode())
    digest = sha256((out/"release.zip").read_bytes()).hexdigest()
    (out/"job.json").write_text(json.dumps({
        "sha256": digest, "expires_at": time.time() + 7 * 86400,
        "base_files": {
            ("backend/dama_lite/" if name.endswith(".py") else "ui/dist/") + name: value
            for name, value in PINS.items()
        }
    }, indent=2), encoding="utf-8")
    print(digest)

if __name__=="__main__":
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
