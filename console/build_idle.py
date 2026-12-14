"""Update the read-only status presentation in the signed veille.1 kiosk."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from build_category import edit, local, PIN
from build_lists import name

PINS = {
    "index.html": "3e754fb235a66e0796e7772464651e281fbd37e6134f3d7895c4d2f7931b588d",
    "damocles-logo.svg": PIN["damocles-logo.svg"],
    "js": "9d37790c8b04525d7db950eac9f9bff1a527e423ab171c43509c5dfc1d3c1ae9",
    "css": "d242f7083a05c4449f181c376324667823cf78920f8dcbee40bd10442cad5429",
}


def adapt(js):
    def span(start, end):
        start_at = js.index(start)
        return js[start_at:js.index(end, start_at)]

    manual = span('"aria-label":s?.heat_test?.active?', 'children:[i.jsx(pf,')
    hook = span("// Timers are intentionally independent", "  function duration(ts)")
    mood = span("    const alert = !online || status?.thermal.fault", "    React.useEffect(")
    indicator = span("      const enabled=status?.thermal?.heating_enabled;", '      return h("button"')
    caption = span("s?.heat_test?.request_pending?s.heat_test.pending_action", "})]})")
    changed = edit(js,
        (hook, local("idle.js")+"\n"),
        (mood, "    const mood=ui.mood;\n"),
        (indicator, "      const {enabled,label}=ui.heat;\n"),
        ('function up(){const[s,T]', 'function up(){const [pollOK,reportPoll]=A.useState(false);const[s,T]'),
        ('ul.current=0,T(h),o(!0);','ul.current=0,reportPoll(true),T(h),o(!0);'),
        ('catch{ul.current+=1,ul.current>=np', 'catch{reportPoll(false),ul.current+=1,ul.current>=np'),
        ('useConsole(S,!!(W||Ue),E,s,b,', 'useConsole(S,!!(W||Ue),E,s,b&&pollOK,'),
        ('s?.thermal.cpu_warning&&i.jsxs("div"', 'desk.heat.notice&&i.jsx("div",{role:"alert",'
         'className:"warning-strip critical dml-telemetry",children:desk.heat.notice}),'
         's?.thermal.cpu_warning&&i.jsxs("div"'),
        ('"reading heat-button "+(s?.heat_test?.active?"heat-active":s?.thermal.ready?"ok":"warm")',
         '"reading heat-button "+(desk.heat.enabled===true?"heat-active":desk.heat.enabled===false?"warm":"")'),
        ('_f(s?.thermal.temperature_c??null)', '_f(desk.heat.notice||!pollOK?null:s?.thermal.temperature_c??null)'),
        (caption, "desk.heat.caption"))
    if changed.count(manual)!=1 or changed.count("onClick:")!=js.count("onClick:"):
        raise ValueError("Unexpected change to the existing manual controls")
    return changed


def prepare(root, out):
    def load(kind):
        data = (root/name(kind, PINS[kind])).read_bytes()
        if sha256(data).hexdigest() != PINS[kind]:
            raise ValueError(f"Different base for {kind}")
        return data.decode()

    html = load("index.html")
    payload = {"damocles-logo.svg":load("damocles-logo.svg")}
    for kind, body in (("js",adapt(load("js"))), ("css",load("css"))):
        path = name(kind,sha256(body.encode()).hexdigest())
        html = edit(html, (name(kind, PINS[kind]),path))
        payload[path] = body
    payload["index.html"] = html
    out.mkdir(exist_ok=True, parents=True)
    with ZipFile(out/"console.zip", "w") as archive:
        for path, content in sorted(payload.items()):
            info = ZipInfo("dist/"+path)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content.encode(), compress_type=ZIP_DEFLATED, compresslevel=9)
            target = out/"dist"/path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(content.encode())
    print(sha256((out/"console.zip").read_bytes()).hexdigest())


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
