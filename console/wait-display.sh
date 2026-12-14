#!/bin/sh
# Probe the same GTK layer interface as the notification. A socket alone
# may already exist when the compositor is not yet answering requests.
set -eu
: "${XDG_RUNTIME_DIR:?}" "${WAYLAND_DISPLAY:?}"
for attempt in $(seq 1 36); do
  if [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ] &&
      NO_AT_BRIDGE=1 /usr/bin/timeout 3s /usr/bin/python3 -I -c '
import ctypes, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
if not Gtk.init_check()[0]:
    raise SystemExit(1)
raise SystemExit(0 if ctypes.CDLL("libgtk-layer-shell.so.0").gtk_layer_is_supported() else 1)
' 2>/dev/null; then
    exit 0
  fi
  sleep 0.5
done
echo "Wayland unavailable for maintenance notifications" >&2
exit 1
