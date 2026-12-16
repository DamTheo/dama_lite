"""One-shot UI delivery. No device controls, service restart or direct DB access."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import select
import signal
import subprocess
import sys
import time
from urllib.request import urlopen


BASE = "0.3.4-energie.1"
BASE_SHA = "53bb74fc866d3e61ed3ebfeffa80bc0ec5a2ec3643ea51a9b859c3a2319b6ad9"
VERSION = "0.3.5-tactile.1"
DIGEST = "91ab6653b0ef5c0b1d61917fc20bf355a884ee4904a9fc516495969e31b488b2"
HOME = Path.home()
ORIGIN = "http://127.0.0.1:8765"


def idle(status):
    """Fail closed if a snapshot does not expressly confirm idle standby."""
    energy = status.get("energy") or {}
    return (status.get("power") == "on"
            and energy.get("mode") == "sleep" and energy.get("standby") is True
            and not energy.get("error") and not energy.get("wake_requested")
            and not status.get("thermal", {}).get("fault")
            and not status.get("ui_selected_camera") and not status.get("shutdown_confirmation_required")
            and status.get("kit_preparations") == [] and status.get("pending_uploads") == 0
            and not status.get("temperature_alerts") and not status.get("sync_problem_camera_slots")
            and all(t.get("state") == "stopped" or
                    (t.get("state") in ("fault","interrupted") and t.get("acknowledged"))
                    for t in status["tests"])
            and len(status["cameras"]) == 8
            and all(not c.get("active_test") and c.get("connected") and c.get("health") == "available"
                    for c in status["cameras"]))


def agent(action, manifest=None, package=None):
    path = HOME / ".local/lib/dama-lite/kyros-maintenance.py"
    request = {"action":action,"serie":runpy.run_path(str(path))["identite"]()}
    command = [sys.executable,"-I",str(path)]
    if action in ("installer","qualifier"):
        command.append("--flux-paquet")
        request["manifeste"] = manifest
    elif action != "etat":
        raise ValueError("Unsupported action")
    result = subprocess.run(command, input=(json.dumps(request)+"\n").encode()+(package or b""),
                            capture_output=True, timeout=60, check=True)
    return json.loads(result.stdout)


def quiet():
    with urlopen(ORIGIN+"/api/status",timeout=5) as reply:
        return idle(json.load(reply))


def ready(state, version, digest):
    return (state.get("version") == version and state.get("sha256") == digest
            and state.get("etat") == "PRET" and state.get("confiance") is True
            and state.get("disponiblePourRedemarrer") is True
            and not state.get("preparee") and not state.get("echec"))


def kiosk_arguments(raw):
    # Chromium can rewrite argv as one space-separated process title. Its
    # startup URL stays on the command line even after the recovery page
    # redirects to the main application. Accept only the two local roots.
    args = raw.replace(b"\0",b" ").split()
    targets = [a for a in args if b"://" in a]
    return (b"--kiosk" in args and not any(a.startswith(b"--type=") for a in args)
            and len(targets) == 1
            and targets[0].removesuffix(b"/") in (ORIGIN.encode(), b"http://127.0.0.1:8766"))


def kiosk():
    found = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if path.stat().st_uid != os.getuid() or (path.parent/"comm").read_text().strip() != "chromium":
                continue
            if kiosk_arguments(path.read_bytes()):
                found.append(int(path.parent.name))
        except OSError:
            continue
    return found[0] if len(found)==1 else None


def replace_display(pid):
    # Only refresh this dedicated, sleeping kiosk. Never touch another browser.
    launcher = HOME/"dama-lite-staging/deploy/start-kiosk.sh"
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    display = os.environ.get("WAYLAND_DISPLAY")
    if (not pid or not runtime or not display or not (Path(runtime)/display).is_socket()
            or not os.access(launcher,os.X_OK) or not hasattr(os,"pidfd_open")
            or not hasattr(signal,"pidfd_send_signal")):
        return "NEXT_REFRESH"
    fd = os.pidfd_open(pid)
    try:
        if kiosk()!=pid or not ready(agent("etat"),VERSION,DIGEST) or not quiet():
            return "NEXT_REFRESH"
        signal.pidfd_send_signal(fd,signal.SIGTERM)
        if not select.select([fd],[],[],12)[0]:
            return "NEXT_REFRESH"
    finally:
        os.close(fd)
    if not kiosk():
        os.chdir(HOME)
        os.execl(str(launcher),str(launcher))


def refresh():
    # Start the replacement in the graphical user session *before* closing
    # anything. A failed systemd launch leaves the existing console intact.
    pid = kiosk()
    if not pid or not quiet():
        return "NEXT_REFRESH"
    subprocess.run(["systemd-run","--user","--collect","--quiet","--property=Type=exec",
                    "--unit=dml-touch-kiosk",sys.executable,"-I","-B",str(Path(__file__).resolve()),
                    "--display",str(pid)],check=True,timeout=12)
    for _ in range(40):
        time.sleep(0.5)
        current = kiosk()
        if current and current != pid:
            return "KIOSK_STARTED"
    return "NEXT_REFRESH" if kiosk() else "CHECK_DISPLAY"


def run(directory, check=False):
    manifest = json.loads((directory/"manifest.json").read_text())
    package = (directory/"console.zip").read_bytes()
    if ("contenu" in manifest or manifest.get("version") != VERSION
            or manifest["sha256"] != DIGEST or sha256(package).hexdigest() != DIGEST
            or manifest.get("taille") != len(package)):
        raise ValueError("Unexpected UI package")
    if time.time() > float((directory/"expires").read_text()):
        return "EXPIRED"
    previous = directory.parent/"energy-update/result.json"
    if not previous.exists():
        return "WAITING_BASE"
    record = json.loads(previous.read_text())
    if (record.get("state"),record.get("version"),record.get("sha256")) != ("INSTALLED",BASE,BASE_SHA):
        return "CHECK_BASE"
    state = agent("etat")
    if state.get("version") == VERSION and state.get("sha256") == DIGEST:
        return "INSTALLED"
    if not ready(state,BASE,BASE_SHA) or not quiet():
        return "WAITING_IDLE"
    if check:
        return "READY"
    verdict = agent("qualifier",manifest,package)
    if (verdict.get("sha256") != DIGEST or len(verdict.get("essais",[])) != 5
            or not all(item.get("ok") for item in verdict["essais"])):
        return "CHECK_QUALIFICATION"
    if not ready(agent("etat"),BASE,BASE_SHA) or not quiet():
        return "WAITING_IDLE"
    reply = agent("installer",manifest,package)
    if reply.get("resultat") == "REFUSEE" and reply.get("reportable"):
        return "WAITING_IDLE"
    if (reply.get("resultat") not in ("INSTALLEE","DEJA_INSTALLEE")
            or reply.get("sha256") != DIGEST or reply.get("version") != VERSION):
        return "CHECK_INSTALL"
    return "INSTALLED_"+refresh()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--display":
        replace_display(int(sys.argv[2]))
        sys.exit(0)
    folder = Path(__file__).resolve().parent
    check = "--check" in sys.argv
    try:
        outcome = run(folder,check=check)
    except (OSError,subprocess.SubprocessError) as exc:
        outcome = "WAITING_"+type(exc).__name__
    except (KeyError,ValueError,TypeError):
        outcome = "CHECK_INPUT"
    print(outcome,flush=True)
    if not check and not outcome.startswith("WAITING"):
        tmp = folder/".result.tmp"
        tmp.write_text(json.dumps({"state":outcome,"version":VERSION,"sha256":DIGEST,"time":time.time()}))
        tmp.replace(folder/"result.json")
        subprocess.run(["systemctl","--user","disable","--now","dml-touch-update.timer"],check=False)
