"""Energy policy for the existing HeatTestPanel, without GPIO or systemd access.

The service calls tick while holding its lock and the acquisition scheduler's
idle guard. UI requests report activity, never elapsed time or a desired relay
state. Only the existing manual owner's start/stop methods issue commands.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import tempfile
import time

SLEEP_S = 4 * 60 * 60
UI_LEASE_S = 45
STATE_FILE = "energy-state.json"


def standby_saved(directory: Path) -> bool:
    path = directory / STATE_FILE
    try:
        if path.is_symlink() or path.stat().st_size > 256:
            raise ValueError("État de veille invalide.")
        data = json.loads(path.read_text(encoding="utf-8"))
        if set(data) != {"standby"} or type(data["standby"]) is not bool:
            raise ValueError("État de veille invalide.")
        return data["standby"]
    except FileNotFoundError:
        return False


def standby_inhibits(directory: Path) -> bool:
    try:
        return standby_saved(directory)
    except (OSError, ValueError, TypeError):
        return True


def save_standby(directory: Path, standby: bool) -> None:
    fd, filename = tempfile.mkstemp(dir=directory, prefix=".energy-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"standby": standby}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(filename, directory / STATE_FILE)
        # Persist only state transitions. Polls never write to the SD card.
        if hasattr(os, "O_DIRECTORY"):
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        Path(filename).unlink(missing_ok=True)


class EnergyState:
    def __init__(self, directory: Path, *, clock=time.monotonic):
        self.directory = directory
        self.clock = clock
        self.last = clock()
        self.seen = None
        self.quiet = None
        self.error = None
        try:
            self.standby = standby_saved(directory)
        except (OSError, ValueError, TypeError):
            self.standby = True
            self.error = "État de veille illisible. Vérifier la commande manuelle."
        self.mode = "stopping" if self.standby else "awake"
        self.wake_requested = False
        self.stop_requested = False

    def snapshot(self):
        return {"mode": self.mode, "standby": self.standby,
                "error": self.error, "wake_requested": self.wake_requested}

    def activity(self, event: str) -> None:
        if event not in {"poll", "input", "wake"}:
            raise ValueError("Événement d'activité invalide.")
        now = self.clock()
        if self.seen is None or now - self.seen >= UI_LEASE_S:
            self.quiet = None
        self.seen = now
        if event == "poll":
            return
        self.last = self.seen
        if event == "wake" and self.standby:
            # One request is consumed once. Faults require another gesture.
            self.wake_requested = True

    def manual(self, enabled: bool) -> None:
        """Called only after the manual owner's command has been accepted."""
        save_standby(self.directory, False)
        self.standby = False
        self.error = None
        self.mode = "awake"
        self.wake_requested = False
        self.stop_requested = False
        self.last = self.clock()
        self.quiet = None

    @staticmethod
    def safe_status(status, wall=None):
        thermal = status.get("thermal", {})
        heat = status.get("heat_test", {})
        stamp = thermal.get("last_read_at")
        now = time.time() if wall is None else wall
        fresh = (type(stamp) in (float, int) and math.isfinite(stamp)
                 and 0 <= now - stamp < 10)
        faults = (thermal.get("fault") or thermal.get("cpu_warning")
                  or thermal.get("cooldown_active")
                  or heat.get("transition_error") or heat.get("phase") == "failed"
                  or (heat.get("last_record") or {}).get("fault"))
        consistent = (type(heat.get("active")) is bool
                      and thermal.get("heating_enabled") is heat["active"])
        live_heat = (not heat.get("active") or
                     (heat.get("last_record") or {}).get("sample_fresh") is True)
        return bool(status.get("power") == "on" and fresh and not faults
                    and heat.get("gateway_ready") is True and consistent and live_heat)

    @classmethod
    def idle_status(cls, status):
        cameras, tests = status.get("cameras"), status.get("tests")
        return bool(cls.safe_status(status) and isinstance(cameras, list) and cameras
            and isinstance(tests, list)
            and all(t.get("state") == "stopped" or
                    (t.get("state") in {"fault", "interrupted"} and t.get("acknowledged")) for t in tests)
            and all(not c.get("active_test") and
                    (c.get("configured") is False or
                     (c.get("connected") is True and c.get("health") == "available")) for c in cameras)
            and status.get("pending_uploads") == 0
            and status.get("kit_preparations") == []
            and not status.get("ui_selected_camera")
            and not status.get("shutdown_confirmation_required")
            and not status.get("temperature_alerts")
            and not status.get("sync_problem_camera_slots")
            and status.get("sharepoint_configured") is True)

    def tick(self, status, protected: bool, heat):
        now = self.clock()
        current = status.get("heat_test", {})
        pending = current.get("request_pending")
        confirmed_off = current.get("phase") == "inactive" and not current.get("active") and not pending
        online = self.seen is not None and 0 <= now - self.seen < UI_LEASE_S
        eligible = not protected and self.idle_status(status) and not pending and online
        if not eligible:
            self.quiet = None
        elif self.quiet is None:
            self.quiet = now
        if self.standby:
            if current.get("transition_error") or current.get("phase") == "failed":
                self.error = "La commande de chauffe a échoué. Vérifier le bouton manuel."
                self.mode = "error"
                self.wake_requested = False
                return
            if self.wake_requested:
                if pending:
                    return
                self.wake_requested = False
                if not self.safe_status(status):
                    self.error = "Réveil de la chauffe refusé. Vérifier les sondes et les défauts."
                    self.mode = "error"
                    return
                try:
                    if not current.get("active"):
                        # HeatTestPanel.start repeats all physical prechecks and
                        # clears persisted standby only immediately before START.
                        heat.start(machine_power=status["power"], running_tests=status["tests"])
                    else:
                        save_standby(self.directory, False)
                    self.standby = False
                    self.mode = "waking"
                    self.stop_requested = False
                    self.error = None
                    self.last = now
                    self.quiet = None
                except Exception:
                    self.error = "Réveil de la chauffe refusé. Vérifier la commande manuelle."
                    self.mode = "error"
                return
            if confirmed_off:
                self.mode = "sleep" if not self.error else "error"
            elif not pending and not self.stop_requested and not protected and self.safe_status(status):
                heat.stop()
                self.stop_requested = True
                self.mode = "stopping"
            return
        if self.mode == "waking":
            if current.get("transition_error") or current.get("phase") == "failed":
                self.error = "Reprise de la chauffe non confirmée. Vérifier le bouton manuel."
                self.mode = "error"
            elif current.get("active") and not pending and self.safe_status(status):
                self.mode = "awake"
            return
        if self.error or self.quiet is None or now - max(self.last, self.quiet) < SLEEP_S:
            return
        # The scheduler remains locked through this persistence and STOP.
        save_standby(self.directory, True)
        self.standby = True
        self.mode = "stopping"
        if not confirmed_off:
            try:
                heat.stop()
                self.stop_requested = True
            except Exception:
                self.error = "Arrêt de la chauffe non confirmé. Veille suspendue."
                self.mode = "error"
        else:
            self.mode = "sleep"
