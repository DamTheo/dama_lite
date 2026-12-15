"""Reproducible, UI-only update from the exact 0.3.4-energie.1 distribution."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from build_category import edit, local, PIN
from build_lists import name

PINS = {
    "index.html": "d58239f7f7a804efd25a3ed7ecdd084da49ad122848b68cf098853d7f3c7f01c",
    "damocles-logo.svg": PIN["damocles-logo.svg"],
    "js": "4937b9d2edada4f2c31dc7fd085d320f974679a865e39b62fa1104032e1ca47a",
    "css": "d0d5d6efbffb27d8fd0f7c2fe00018a90160249c765669d51c560c1f73ce428a",
}


def touch(js):
    anchor = 'function Pg({data:s,selectedWell:T,onSelectWell:b})'
    sample = ('i.jsxs("label",{children:["Type d’échantillon",i.jsxs("select",{value:Nt,onChange:h=>gt(h.target.value),'
              'children:[i.jsx("option",{value:"unknown",children:"Non renseigné"}),'
              'i.jsx("option",{value:"specimen",children:"Prélèvement"}),'
              'i.jsx("option",{value:"routine_isolate",children:"Isolat de routine"})]})]})')
    channel = ('i.jsxs("select",{"aria-label":"Canal de couleur mesuré",value:Object.hasOwn(Pu,z)?z:"",'
               'onChange:U=>S(U.target.value||"color"),children:[i.jsx("option",{value:"",children:"RVB / Lab"}),'
               '["RVB","Lab"].map(U=>i.jsx("optgroup",{label:U,children:Object.entries(Pu).filter(([,rt])=>rt.group===U)'
               '.map(([rt,Y])=>i.jsx("option",{value:rt,children:Y.label},rt))},U))]})')
    # Place the channel row below the three original display modes, outside their group.
    js = edit(js,
              (anchor, local("touch.js") + "\n" + anchor),
              ('function Nav({ui,screen,running,pending}) {',
               'function Nav({ui,screen,running,pending}) {useDmlSwipeTabs(ui,screen);'),
              ('className:"kit-plan-toggle",onClick:', 'className:"kit-plan-toggle","aria-expanded":lt,onClick:'),
              ('"Signal détecté"]}),i.jsxs("span",{children:[i.jsx("i",{className:"kit-dot-',
               '"Signal du puits"]}),i.jsxs("span",{children:[i.jsx("i",{className:"kit-dot-'),
              ('i.jsxs("details",{className:"kit-science-summary",children:',
               'i.jsxs("details",{className:"kit-science-summary",onToggle:e=>{if(e.currentTarget.open)'
               'e.currentTarget.scrollIntoView({block:"start"})},children:'),
              (sample, 'i.jsx(DmlSamplePicker,{value:Nt,onChoose:gt})'),
              (',' + channel + ']})]})', ']}),i.jsx(DmlChannelPicker,{value:z,onChoose:S,channels:Pu})]})'),
              ('className:"kit-science-summary",role:"status"',
               'className:"kit-science-summary"+(s.science.finished?"":" dml-pending"),role:"status"'),
              ('children:"ID"})," ",s.science.id.summary',
               'children:s.science.finished?"ID":s.state==="running"?"ID provisoire":"ID · cycle incomplet"})," ",s.science.id.summary'),
              ('const ie=await Tg(le);if(!h)return;ee(ie)',
               'const ie=await Tg(le);if(!h)return;if(ie?.test_id!==le)throw new Error("Dossier différent");ee(ie)'),
              ('S==="analysis"&&(at&&at.test_id===bt?',
               'S==="analysis"&&(St?i.jsx("div",{className:"empty-tests dml-refresh-error",role:"alert",'
               'children:"Actualisation interrompue\\nDonnées masquées · nouvelle tentative automatique"}):at&&at.test_id===bt?'),
              ('St?"Courbes indisponibles : "+St:"Chargement des courbes KIT…"', '"Chargement des courbes KIT…"'))
    if 'i.jsxs("select",' in js or 'i.jsx("select",' in js:
        raise ValueError("Unexpected native select")
    return js


def prepare(root, out):
    def load(kind):
        data = (root/name(kind, PINS[kind])).read_bytes()
        if sha256(data).hexdigest() != PINS[kind]:
            raise ValueError(f"Different base for {kind}")
        return data.decode()

    html = load("index.html")
    payload = {"damocles-logo.svg":load("damocles-logo.svg")}
    for kind, body in (("js",touch(load("js"))), ("css",load("css")+"\n"+local("touch.css"))):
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
