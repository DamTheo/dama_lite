"""Build the configurable acquisition duration from a verified production snapshot."""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json,sys
from build_category import edit

PINS = {
    "backend/dama_lite/store.py": "9ac5dec9d36eeafb43988282353313e8ff8d3f6927dc6e67c1535bc2af3dc501",
    "backend/dama_lite/server.py": "7965a8f0ec9b0bc6049262a6dd78a9f2ba6da7c816caa43aaa8892b342f0face",
    "backend/dama_lite/sessions.py": "4329675a7f39c9b59feb1125cb62404bc5a21fb234b4c764e5a6798c7263eb3e",
    "ui/dist/index.html": "4c4a3687e1ad938b5f0084dad5931589eb8275c459c877530c518cb219dc8a4c",
    "ui/dist/assets/console-3b0a5b2b55c04a.js": "3b0a5b2b55c04a325a88b0899a3d9c30ee09edb9e3f0bf32311c0d1448f64d0b",
    "ui/dist/assets/console-d118d137578ee4.css": "d118d137578ee4d7f892642ce657a17db9469c540cbd66e8fb8b8529c9f06c77",
    "ui/dist/damocles-logo.svg": "9ab18b9a9a85c7bec3bc241e0198a3ed47b4de156d215d0b4e10dd4a5f99b464"
}

def prepare(base,out):
    for path, digest in PINS.items():
        if sha256((base/path).read_bytes()).hexdigest() != digest:
            raise ValueError("Unexpected base file "+path)
    files={}
    def read(f): return (base/f).read_text(encoding="utf-8")
    def put(f,s): files[f]=s
    duration = '''"""Immutable per-acquisition duration, in whole hours."""
DEFAULT_HOURS = 8
MAX_HOURS = 9999


def require_duration(value=DEFAULT_HOURS):
    if type(value) is not int or not 1 <= value <= MAX_HOURS:
        raise ValueError("Durée attendue en heures entières, de 1 à 9999.")
    return value


def hours(test):
    value = test.get("duration_hours")
    return DEFAULT_HOURS if value is None else require_duration(value)
'''
    put("backend/dama_lite/duration.py",duration)
    for name in ("store","sessions","server"):
        f="backend/dama_lite/"+name+".py"
        s=read(f)
        anchor="from __future__ import annotations"
        s=edit(s,(anchor,anchor+"\nfrom .duration import require_duration, hours"))
        if name=="store":
            s=edit(s,
              ('("kit_population", "ALTER TABLE tests ADD COLUMN kit_population TEXT NOT NULL DEFAULT \'unknown\'"),',
               '("duration_hours", "ALTER TABLE tests ADD COLUMN duration_hours INTEGER NOT NULL DEFAULT 8 CHECK(duration_hours BETWEEN 1 AND 9999)"),\n                ("kit_population", "ALTER TABLE tests ADD COLUMN kit_population TEXT NOT NULL DEFAULT \'unknown\'"),'),
              ('category: str | None = None) -> dict:\n        item = {',
               'category: str | None = None, duration_hours: int = 8) -> dict:\n        duration_hours = require_duration(duration_hours)\n        item = {'),
              ('"kit_population": kit_population, "category": category,',
               '"kit_population": kit_population, "category": category, "duration_hours": duration_hours,'),
              ('well_rois_json,kit_population,category)"','well_rois_json,kit_population,category,duration_hours)"'),
              (':well_rois_json,:kit_population,:category)"',':well_rois_json,:kit_population,:category,:duration_hours)"'))
        elif name=="sessions":
            s=edit(s,
              ('>= MAX_TEST_DURATION_SECONDS','>= hours(test) * 3600'),
              ('category: str | None = None) -> dict:\n        name = validate_test_name(name)',
               'category: str | None = None, duration_hours: int = 8) -> dict:\n        duration_hours = require_duration(duration_hours)\n        name = validate_test_name(name)'),
              ('well_rois=roi_snapshot,','well_rois=roi_snapshot, duration_hours=duration_hours,'),
              ('"Durée maximale de 8 h atteinte"', 'f"Durée prévue de {hours(test)} h atteinte"'),
              ('LOG.info("Analyse %s terminée automatiquement à 8 h", test["name"])',
               'LOG.info("Analyse %s terminée automatiquement après %s h", test["name"], hours(test))'))
        else:
            s=edit(s,
              ('category = require_category(body.pop("category", None))',
               'category = require_category(body.pop("category", None))\n                    duration_hours = require_duration(body.pop("duration_hours", 8))'),
              ('mode, kit_slot, category=category, **extra)',
               'mode, kit_slot, category=category, duration_hours=duration_hours, **extra)'))
        compile(s,f,"exec")
        put(f,s)
    root=base/"ui/dist"
    html=read("ui/dist/index.html")
    import re
    jsname=re.search(r'src="/(assets/[^"]+\.js)"',html)[1]
    cssname=re.search(r'href="/(assets/[^"]+\.css)"',html)[1]
    js=(root/jsname).read_text(encoding="utf-8")
    js=edit(js,
      ('function Ng(s,T,b="rd",o,S="unknown",category)', 'function Ng(s,T,b="rd",o,S="unknown",category,duration_hours=8)'),
      ('kit_population:S,category}:{camera:s,name:T,category}', 'kit_population:S,category,duration_hours}:{camera:s,name:T,category,duration_hours}'),
      ('const [folderCategory,chooseCategory]=A.useState(null);',
       'const [durationHours,setDurationHours]=A.useState(8);\nconst [folderCategory,chooseCategory]=A.useState(null);'),
      ('A.useLayoutEffect(()=>{chooseCategory(null)},[S,z,Q,U]);',
       'A.useLayoutEffect(()=>{chooseCategory(null);setDurationHours(8)},[S,z,Q,U]);'),
      ('h.kitSlot??void 0,Nt,folderCategory)', 'h.kitSlot??void 0,Nt,folderCategory,durationHours)'),
      ('b=Math.max(0,8*3600-T)', 'b=Math.max(0,(s.duration_hours??8)*3600-T)'),
      ('/(8*3600*1e3)', '/((s.duration_hours??8)*3600*1e3)'),
      ('lp(h)," % des 8 h · temps restant "', 'lp(h)," % de ",h.duration_hours??8," h · temps restant "'),
      ('"Une photo immédiate puis toutes les 5 minutes, 8 h maximum."',
       '"Une photo immédiate puis toutes les 5 minutes pendant "+durationHours+" h."'),
      ('i.jsxs("button",{className:"action primary launch"',
       '''i.jsxs("div",{className:"duration-control",role:"group","aria-label":"Durée de l’acquisition",children:[
i.jsx("span",{children:"Durée"}),
i.jsx("button",{type:"button","aria-label":"Retirer une heure",disabled:W||durationHours<=1,onClick:()=>setDurationHours(v=>Math.max(1,v-1)),children:"−"}),
i.jsxs("output",{"aria-live":"polite",children:[durationHours," h"]}),
i.jsx("button",{type:"button","aria-label":"Ajouter une heure",disabled:W||durationHours>=9999,onClick:()=>setDurationHours(v=>Math.min(9999,v+1)),children:"+"})
]}),i.jsxs("button",{className:"action primary launch"'''))
    css=(root/cssname).read_text(encoding="utf-8")+'''
.duration-control{display:flex;align-items:center;gap:8px;flex:none;padding:5px 0}
.duration-control>span{font-size:12px;font-weight:700;flex:1}
.duration-control button{height:52px;min-width:54px;border:1px solid #67604a;border-radius:12px;background:#282722;color:#ffdf60;font-size:30px;touch-action:pan-y}
.duration-control output{min-width:58px;text-align:center;color:#ffdf60;font-size:23px;font-weight:650;font-variant-numeric:tabular-nums}
.duration-control button:disabled{opacity:.35}
.setup-detail .kit-plan-toggle{min-height:36px}
.setup-detail{gap:5px}
.setup-detail .slot-pick{min-height:38px;padding:7px}
.setup-detail .dml-samples button{min-height:40px}
.setup-detail input{min-height:39px;padding:7px}
.setup-detail .launch{min-height:44px}
'''
    for kind,body,old in (("js",js,jsname),("css",css,cssname)):
        f="assets/console-"+sha256(body.encode()).hexdigest()[:14]+"."+kind
        html=edit(html,(old,f))
        put("dist/"+f,body)
    put("dist/index.html",html)
    put("dist/damocles-logo.svg",(root/"damocles-logo.svg").read_text(encoding="utf-8"))
    out.mkdir(parents=True,exist_ok=True)
    with ZipFile(out/"release.zip","w") as z:
        for f,s in sorted(files.items()):
            p=out/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(s.encode())
            zi=ZipInfo(f);zi.create_system=3;zi.external_attr=0o100644<<16
            z.writestr(zi,s.encode(),compress_type=ZIP_DEFLATED,compresslevel=9)
    print(sha256((out/"release.zip").read_bytes()).hexdigest())
if __name__=="__main__":
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
