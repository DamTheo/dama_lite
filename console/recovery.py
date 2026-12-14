"""Generate the loopback recovery update. Do not change shutdown, Wi-Fi or CSP."""
import hashlib
from pathlib import Path
import sys

PY = "ed71e77c86d7020cfa2f2cbdffc0e756217d1999f0dc55a0510f26885bf4ad9c"
HTML = "f5131431ad89acbee158e51b4dbbc46e8a26eaf60b087ea5571016f6c607bdf5"


def load(folder, ext, expected):
    value = (folder / ("dama-lite-recovery." + ext)).read_bytes()
    if hashlib.sha256(value).hexdigest() != expected:
        raise ValueError("Incompatible recovery baseline")
    return value.decode("utf8")


def build(folder):
    script = load(folder,"py",PY)
    html = load(folder,"html",HTML)
    get = '''        if path == "/application-ready":
            import http.client
            conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=1.5)
            ready = False
            try:
                conn.request("GET", "/api/health")
                response = conn.getresponse()
                ready = response.status == 200 and json.loads(response.read(1024)) == {"status": "on"}
            except (OSError, ValueError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            self.reply(200, {"ready": ready})
            return
'''
    check = '''// Yield only on untouched recovery screens. Never interrupt an operator.
let manual = false, stable = 0;
for (const event of ["pointerdown", "keydown", "input", "wheel", "click"]) {
  document.addEventListener(event, () => { manual = true }, { capture: true, once: true });
}
async function recoverHome() {
  if (manual) return;
  try {
    const {ready} = await api("/application-ready");
    stable = ready === true ? stable + 1 : 0;
    if (stable >= 2 && !manual && !busy && !currentPending &&
        !document.getElementById("password").value && !document.getElementById("ssid").value) {
      location.replace("http://127.0.0.1:8765/");
      return;
    }
  } catch { stable = 0; }
  if (!manual) setTimeout(recoverHome, 2500);
}
setTimeout(recoverHome, 2000);
'''
    anchor = '        if path == "/health":'
    assert script.count(anchor)==1 and html.count("</script>")==1
    script = script.replace(anchor,get+anchor)
    html = html.replace("</script>",check+"</script>").replace('"Non connect?"','"Non connecté"').replace('" ? "', '" · "')
    compile(script,"recovery.py","exec")
    (folder/"ready.py").write_bytes(script.encode())
    (folder/"ready.html").write_bytes(html.encode())


if __name__=="__main__":
    build(Path(sys.argv[1]))
