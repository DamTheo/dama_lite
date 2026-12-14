"""Build the folder classification update against the exact console.2 application."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).parent
BACK = "backend/dama_lite/"
JS = "assets/console-0f8eb25d243a1b.js"
CSS = "assets/console-f46db27d8f0ccf.css"
PIN = {
    "server.py": "1e88c054e2ba8146e8b6871ec42f60693a71b61e6e378cd1dd3d8c907d7a8941",
    "store.py": "ce18f01284731a2e15afcbdfe067177df98b93b5189db53cc97d064b53e0b0ba",
    "sessions.py": "1e806f62df06ad0da1e31f0b3a7096da509e3d8e34c4e65d545c2532225e97c2",
    "sharepoint.py": "30a91a9e20c6c77065b9d0d8e22e022575090d3e0b6e89c86fd40d257656dfca",
    "receipt.py": "1b648ce754c218da5aba77818812a74f62a77ec0346d3711f03b2612680ba709",
    JS: "0f8eb25d243a1be8e22b9347aa18636cc41b9826c3975dbe618aaf2e3bc7da2d",
    CSS: "f46db27d8f0ccff56f366f2adc39d2af5b91f6ed2a6c8e98d2769fa89c7ba5c4",
    "index.html": "e2607dc06feb56d47877cd8aed5f00a231d488e844b5750675560ea7d8d5430a",
    "damocles-logo.svg": "9ab18b9a9a85c7bec3bc241e0198a3ed47b4de156d215d0b4e10dd4a5f99b464",
}


def edit(source, *changes):
    for old, new in changes:
        if source.count(old) != 1:
            raise ValueError(f"Expected one anchor {old!r}, found {source.count(old)}")
        source = source.replace(old, new)
    return source


def local(name):
    return (HERE / name).read_text(encoding="utf-8")


def assemble(base, out):
    def read(name):
        data = (base / (BACK if name.endswith(".py") else "ui/dist") / name).read_bytes()
        if sha256(data).hexdigest() != PIN[name]:
            raise ValueError("Different base file: " + name)
        return data.decode("utf-8")

    payload = {BACK+"dossier.py": local("dossier.py")}
    future = "from __future__ import annotations\n"
    payload[BACK+"server.py"] = edit(read("server.py"),
        (future, future+"from .dossier import require_category\n"),
        ('if path == "/api/tests":\n', 'if path == "/api/tests":\n'
         '                    category = require_category(body.pop("category", None))\n'),
        ('mode, kit_slot, **extra)', 'mode, kit_slot, category=category, **extra)'))
    argument = 'kit_population: str = "unknown") -> dict:'
    add_category = (argument, 'kit_population: str = "unknown",\n'
                    '                 category: str | None = None) -> dict:')
    payload[BACK+"sessions.py"] = edit(read("sessions.py"), add_category,
        ('well_rois=roi_snapshot,\n', 'well_rois=roi_snapshot,\n'
         '                                           **({"category": category} if category is not None else {}),\n'))
    payload[BACK+"store.py"] = edit(read("store.py"), add_category,
        (future, future+"from .dossier import enqueue_category\n"),
        ('("kit_population", "ALTER TABLE',
         '''("category", "ALTER TABLE tests ADD COLUMN category TEXT CHECK(category IN ('routine','recherche'))"),\n'''
         '                ("kit_population", "ALTER TABLE'),
        ('"kit_population": kit_population,', '"kit_population": kit_population, "category": category,'),
        ('well_rois_json,kit_population)"', 'well_rois_json,kit_population,category)"'),
        (':well_rois_json,:kit_population)"', ':well_rois_json,:kit_population,:category)"'),
        ('                item,\n            )\n        return item',
         '                item,\n            )\n            if category is not None:\n'
         '                enqueue_category(self._db, item)\n        return item'),
        ('AS number FROM images WHERE test_id=?"', 'AS number FROM images WHERE test_id=? AND sequence>=0"'),
        ('SELECT i.*, t.folder_id FROM images', 'SELECT i.*, t.folder_id, t.category FROM images'),
        ('ORDER BY i.taken_at LIMIT ?', 'ORDER BY i.taken_at, i.sequence LIMIT ?'),
        ('for row in paths)', 'for row in paths if row["path"])'))
    payload[BACK+"sharepoint.py"] = edit(read("sharepoint.py"),
        (future, future+"from . import dossier\n"),
        ('    def upload_text(', '''    def upload_category(self, folder_id: str, category: str) -> str:
        data = dossier.document(category)
        self._verify_drive()
        return deliver(self._exchange, self.cfg.drive_id, folder_id, dossier.FILE, data,
                       "application/json; charset=utf-8")

    def upload_text('''),
        ('                    path = Path(item["path"])',
         '''                    if item.get("sequence") == dossier.SEQUENCE:
                        if item["filename"] != dossier.FILE or item["path"]:
                            raise SharePointError("Document de catégorie incohérent")
                        self.client.upload_category(item["folder_id"], item["category"])
                        self.store.mark_uploaded(item["id"])
                        continue
                    path = Path(item["path"])'''))
    payload[BACK+"receipt.py"] = edit(read("receipt.py"),
        ('        if name.endswith(".png"):', '''        if name == "categorie.json":
            raise ReceiptError("Catégorie distante différente, choix local conservé")
        if name.endswith(".png"):'''))
    js = edit(read(JS),
        ('function up(){const[s,T]', local("category.js")+'\nfunction up(){const[s,T]'),
        ('const desk=dmlConsole.useConsole(',
         '''const [folderCategory,chooseCategory]=A.useState(null);
A.useLayoutEffect(()=>{chooseCategory(null)},[S,z,Q,U]);
const desk=dmlConsole.useConsole('''),
        ('function Ng(s,T,b="rd",o,S="unknown")', 'function Ng(s,T,b="rd",o,S="unknown",category)'),
        ('kit_population:S}:{camera:s,name:T}', 'kit_population:S,category}:{camera:s,name:T,category}'),
        ('Ng(h.camera,h.name,h.mode,h.kitSlot??void 0,Nt)', 'Ng(h.camera,h.name,h.mode,h.kitSlot??void 0,Nt,folderCategory)'),
        ('async function Bc(){if(Q==="KIT"&&!Y)', 'async function Bc(){if(!folderCategory)return;if(Q==="KIT"&&!Y)'),
        ('"action primary launch",disabled:Q===', '"action primary launch",disabled:!folderCategory||Q==='),
        ('i.jsx("span",{className:"page-counter"', 'S==="setup"?folderPicker(folderCategory,chooseCategory,W||!!it):i.jsx("span",{className:"page-counter"'),
        ('children:"R&D"', 'children:"Plaque"'),
        ('S==="rd"?"R&D":"KIT"', 'S==="rd"?"Plaque":"KIT"'),
        (' R&D — Plaque 96 puits ', ' Plaque 96 puits '),
        ('Non renseigné / hors routine', 'Non renseigné'),
        ('setup:"PRÉPARER "+Q', 'setup:Q==="KIT"?"KIT":"PLAQUE"'),
        ('children:["CAM ",z," · ",Q]', 'children:["CAM ",z," · ",Q==="KIT"?"KIT":"Plaque"]'),
        ('"test-main",children:[i.jsx("strong",{children:h.name})', '"test-main",children:[i.jsxs("strong",{children:[h.name,folderLabel(h)]})'),
        ('i.jsx("span",{children:h.name}),i.jsx("small",{className:h.state', 'i.jsxs("span",{children:[h.name,folderLabel(h)]}),i.jsx("small",{className:h.state'))
    html = read("index.html")
    for previous, data in [(JS, js), (CSS, read(CSS)+"\n"+local("category.css"))]:
        name = "assets/console-"+sha256(data.encode()).hexdigest()[:14]+Path(previous).suffix
        html = edit(html, (previous, name))
        payload["dist/"+name] = data
    payload["dist/index.html"] = html
    payload["dist/damocles-logo.svg"] = read("damocles-logo.svg")
    out.mkdir(exist_ok=True, parents=True)
    with ZipFile(out/"release.zip", "w") as archive:
        for name, content in sorted(payload.items()):
            if name.endswith(".py"):
                compile(content, name, "exec")
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content.encode(), compress_type=ZIP_DEFLATED, compresslevel=9)
            target = out / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(content.encode())
    print(sha256((out/"release.zip").read_bytes()).hexdigest())


if __name__ == "__main__":
    assemble(Path(sys.argv[1]), Path(sys.argv[2]))
