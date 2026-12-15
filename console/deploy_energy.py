"""One-shot scheduling around the installed signed KYROS maintenance agent.

No direct service restart, relay command, package extraction or database write.
The agent performs staging, the idle check, the reboot and the trial/rollback.
"""
from pathlib import Path
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


def atomic(path, value):
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".job-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def ready(state, manifest):
    if state.get("resultat") == "REFUSEE":
        return "WAITING"
    if state.get("echec") == manifest["sha256"]:
        raise ValueError("Échec du contrôle de démarrage, retour arrière à vérifier.")
    if state.get("version") == manifest["version"] and state.get("sha256") == manifest["sha256"]:
        return "INSTALLED" if not state.get("preparee") else "TRIAL"
    if state.get("version") != manifest["versionBase"]:
        raise ValueError("La version de base a changé.")
    if state.get("preparee") not in (None, manifest["sha256"]):
        raise ValueError("Une autre mise à jour est déjà préparée.")
    if not state.get("confiance"):
        raise ValueError("Signature de distribution non approuvée.")
    if state.get("etat") != "PRET" or state.get("disponiblePourRedemarrer") is not True:
        return "WAITING"
    return "STAGED" if state.get("preparee") else "READY"


def run(directory, *, check=False):
    request = json.loads((directory/"job.json").read_text())
    manifest = json.loads((directory/"manifest.json").read_text())
    package = (directory/"release.zip").read_bytes()
    if (hashlib.sha256(package).hexdigest() != manifest["sha256"]
            or len(package) != manifest["taille"] or manifest["sha256"] != request["sha256"]):
        raise ValueError("Paquet modifié après qualification.")
    home = Path.home()
    agent = home/".local/lib/dama-lite/kyros-maintenance.py"
    api = runpy.run_path(str(agent))
    serial = api["identite"]()

    def call(action, *, package=None):
        data = {"action":action,"serie":serial}
        if action in ("qualifier","installer"):
            data["manifeste"] = manifest
        if action == "redemarrer":
            data["sha256"] = manifest["sha256"]
        wire = (json.dumps(data)+"\n").encode()+(package or b"")
        command = [sys.executable,"-I",str(agent)]
        if package is not None:
            command.append("--flux-paquet")
        result = subprocess.run(command,input=wire,
                                capture_output=True,timeout=60,check=True)
        return json.loads(result.stdout)

    state = call("etat")
    action = ready(state, manifest)
    if action == "INSTALLED":
        with urlopen("http://127.0.0.1:8765/api/status",timeout=5) as reply:
            status = json.load(reply)
        energy = status.get("energy")
        if not energy or status.get("power") != "on":
            raise ValueError("Interface énergie non confirmée après installation.")
        atomic(directory/"result.json",dict(state="INSTALLED",version=manifest["version"],
               sha256=manifest["sha256"],time=time.time(),energy=energy,
               heat_active=status.get("heat_test",{}).get("active"),
               thermal_fault=status.get("thermal",{}).get("fault")))
        return "INSTALLED"
    if time.time() > request["expires_at"]:
        raise ValueError("Fenêtre de maintenance expirée.")
    if action in ("WAITING","TRIAL") or check:
        return action
    with urlopen("http://127.0.0.1:8765/api/status",timeout=5) as reply:
        status = json.load(reply)
    if (status.get("ui_selected_camera") or status.get("kit_preparations")
            or status.get("pending_uploads") or status.get("temperature_alerts")
            or status.get("shutdown_confirmation_required")
            or status.get("sync_problem_camera_slots")
            or any(t.get("state") != "stopped" and not
                   (t.get("state") in ("fault","interrupted") and t.get("acknowledged"))
                   for t in status.get("tests",[]))
            or len(status.get("cameras",[])) != 8
            or any(c.get("active_test") or not c.get("connected") or c.get("health") != "available"
                   for c in status.get("cameras",[]))):
        return "WAITING"
    application = home/"dama-lite-staging"
    for rel, expected in request["base_files"].items():
        target = application/rel
        if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError("Fichier de base modifié depuis les essais.")
    if action == "READY":
        verdict = call("qualifier",package=package)
        if (verdict.get("sha256") != manifest["sha256"] or len(verdict.get("essais",[])) != 5
                or any(not item.get("ok") for item in verdict["essais"])):
            raise ValueError("La qualification a échoué.")
        stage = call("installer",package=package)
        if stage.get("resultat") == "REFUSEE" and stage.get("reportable"):
            return "WAITING"
        if stage.get("resultat") != "PREPAREE" or stage.get("sha256") != manifest["sha256"]:
            raise ValueError("Préparation non confirmée.")
    state = call("etat")
    if ready(state,manifest) != "STAGED":
        return "WAITING"
    # First boot of this update is deliberately asleep as requested by the
    # operator. The old runtime ignores this file. The signed new controller
    # reads it before creating a relay and uses the ordinary START path on tap.
    config = json.loads((application/"config.staging.json").read_text())
    state_dir = Path(config.get("state_dir",""))
    if not state_dir.is_absolute():
        state_dir = application/state_dir
    if state_dir.resolve() != (home/"dama-lite-staging-data").resolve():
        raise ValueError("Répertoire de données inattendu.")
    flag=state_dir/"energy-state.json"
    if not (directory/"standby-saved.json").exists():
        previous = json.loads(flag.read_text()) if flag.exists() else None
        atomic(directory/"standby-saved.json",dict(previous=previous))
    atomic(flag,dict(standby=True))
    atomic(directory/"progress.json",dict(state="STAGED",sha256=manifest["sha256"],time=time.time()))
    result = call("redemarrer")
    if result.get("resultat") == "REFUSEE" and result.get("reportable"):
        return "WAITING"
    if result.get("redemarrage") not in ("DEMANDE","ATTENTE"):
        raise ValueError("Réponse de redémarrage inattendue.")
    return result["redemarrage"]


if __name__=="__main__":
    directory=Path(sys.argv[1]).resolve()
    check="--check" in sys.argv
    try:
        outcome=run(directory,check=check)
        print(outcome,flush=True)
    except (OSError,subprocess.SubprocessError) as exc:
        # A restart or unavailable connection is retried by the user timer.
        atomic(directory/"progress.json",dict(state="WAITING",reason=type(exc).__name__,time=time.time()))
        print("WAITING",type(exc).__name__,flush=True)
    except (ValueError,KeyError) as exc:
        # Keep the error concise and private. Never expose captured agent data.
        atomic(directory/"result.json",dict(state="ERROR",reason=str(exc)[:180],time=time.time()))
        print("ERROR",type(exc).__name__,flush=True)
    if not check and (directory/"result.json").exists():
        subprocess.run(["systemctl","--user","disable","--now","dml-energy-update.timer"],
                       check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
