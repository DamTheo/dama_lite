"""Build display-only standby on top of the signed veille.2 kiosk."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from build_category import edit, local, PIN
from build_lists import name

PINS = {
    "index.html": "059c0201c7a8b51f79138d3538391bf36dc5166c936d4f3d0fdfe87fa9e26bec",
    "damocles-logo.svg": PIN["damocles-logo.svg"],
    "js": "813c12c543ab1db106cf5c8b143752344a5c47e26017c0dce8e0eac7c37a787f",
    "css": "d242f7083a05c4449f181c376324667823cf78920f8dcbee40bd10442cad5429",
}


def adapt(js):
    def span(start, end):
        start_at = js.index(start)
        return js[start_at:js.index(end, start_at)]

    manual = span('"aria-label":s?.heat_test?.active?', 'children:[i.jsx(pf,')
    hook = span("// Timers are intentionally independent", "  function duration(ts)")
    indicator = span(',ui.deep ? h("span",{', ');\n    }\n    return h("div", {className:"dml-grid"')
    changed = edit(js,
        (hook, local("idle.js")+"\n"),
        ("      const {enabled,label}=ui.heat;\n", ""),
        ('"Réveiller DAMA Lite. "+label', '"Réveiller DAMA Lite"'),
        (indicator, ""))
    if changed.count(manual)!=1 or changed.count("onClick:")!=js.count("onClick:"):
        raise ValueError("Unexpected change to the existing manual controls")
    return changed


def style(css):
    start = ".machine-root.dml-sleep > :is("
    end = ".dml-rest.deep * { animation:none !important; }"
    old = css[css.index(start):css.index(end)+len(end)]
    return edit(css, (old, local("idle.css").strip()))


def prepare(root, out):
    def load(kind):
        data = (root/name(kind, PINS[kind])).read_bytes()
        if sha256(data).hexdigest() != PINS[kind]:
            raise ValueError(f"Different base for {kind}")
        return data.decode()

    html = load("index.html")
    payload = {"damocles-logo.svg":load("damocles-logo.svg")}
    for kind, body in (("js",adapt(load("js"))), ("css",style(load("css")))):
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
