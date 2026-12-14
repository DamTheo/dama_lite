"""Build the display-only patch using the installed categorie.2 kiosk as input."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from build_category import edit, local, PIN
from build_lists import name

PINS = {
    "index.html": "a7f30f1bfc21e1dacb862c6ecfbb681eb637696901af16771bfb1f7b505f2deb",
    "damocles-logo.svg": PIN["damocles-logo.svg"],
    "js": "cfb53df60a630a5cf3cb2042174820ba99ca77aafe17e55f31369a82877a0dac",
    "css": "e5e0189509a84f2c5fc2bf04f0502653a730f9f3953a0bffae0f079c2bc55250",
}


def adapt(js):
    start = js.index("  const idleMs = 90_000;")
    end = js.index("  function duration(ts)", start)
    hook = "const desk=dmlConsole.useConsole("
    use = js[js.index(hook):js.index(';return i.jsxs("main"', js.index(hook))]
    view = 'i.jsx(dmlConsole.Home,{ui:desk,Face:Cf,Camera:Ef,status:s,online:b,cameras:jl,groups:cl,open:Yl})'
    return edit(js,
        (js[start:end], local("idle.js")+"\n"),
        (use, hook+'S,!!(W||Ue),E,s,b,!!(K||X||it||ue||s?.shutdown_confirmation_required),'
         '!!(Ue||s?.power==="shutdown_failed"))'),
        ('children:[i.jsxs("header",{className:"machine-header"',
         'children:[desk.resting&&'+view+',i.jsxs("header",{className:"machine-header"'),
        ('S==="home"&&'+view, 'S==="home"&&!desk.resting&&'+view),
        ('if (!ui.resting || !surface.current', 'if (!ui.resting || ui.deep || !surface.current'),
        ('[ui.resting, mood]', '[ui.resting, ui.deep, mood]'),
        ('''    if (ui.resting) return h("button", {
      ref:surface, type:"button", className:"dml-rest " + mood, onClick:ui.wake,
      "aria-label":"Ouvrir DAMA Lite"
    },h(Face));''', '''    if (ui.resting) {
      const enabled=status?.thermal?.heating_enabled;
      const label=enabled===true ? "Chauffe active" : enabled===false ? "Chauffe coupée" : "État de chauffe inconnu";
      return h("button", {
        ref:surface, type:"button", className:"dml-rest dml-veil "+mood+(ui.deep?" deep":""),
        onClick:ui.wake, "aria-label":ui.deep ? "Réveiller DAMA Lite. "+label : "Ouvrir DAMA Lite"
      },h(Face,{sleeping:ui.deep}),ui.deep ? h("span",{
        className:"dml-power-state"+(enabled===true?" enabled":"")
      },label) : null);
    }'''))


def prepare(root, out):
    def load(kind):
        data = (root/name(kind, PINS[kind])).read_bytes()
        if sha256(data).hexdigest() != PINS[kind]:
            raise ValueError(f"Different base for {kind}")
        return data.decode()

    html = load("index.html")
    payload = {"damocles-logo.svg":load("damocles-logo.svg")}
    for kind, body in (("js",adapt(load("js"))), ("css",load("css")+"\n"+local("idle.css"))):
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
