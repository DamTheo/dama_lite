"""Repackage the kiosk only. The inputs are from version 0.3.1-categorie.1."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from build_category import edit, local, PIN

PINS = {
    "index.html": "9de457cae343c9b2b40c1d70e67bef13db1bfb0a030e772feaa929f4e38d2d7e",
    "damocles-logo.svg": PIN["damocles-logo.svg"],
    "js": "1d381a3cb568780e055715199bf0a44a52330db3ebd55475c612e1211ae4a568",
    "css": "a2e3ce4c9cdcdf3ad724c9f3294e961ad950ec4c7cef84a9e6186d61c5d0735e",
}


def name(kind, digest):
    return "assets/console-"+digest[:14]+"."+kind if kind in ("js", "css") else kind


def prepare(root, out):
    def load(kind):
        data = (root/name(kind, PINS[kind])).read_bytes()
        if sha256(data).hexdigest() != PINS[kind]:
            raise ValueError(f"Different base for {kind}")
        return data.decode()

    title = 'children:[i.jsx("span",{className:"dml-name-text",children:h.name}),folderLabel(h)]'
    js = edit(load("js"),
              ('"strong",{children:[h.name,folderLabel(h)]}', '"strong",{'+title+'}'),
              ('"span",{children:[h.name,folderLabel(h)]}', '"span",{className:"dml-name",'+title+'}'),
              ('"machine-root"+(desk.resting?', '"machine-root"+(b?"":" dml-offline")+(desk.resting?'),
              ('"small",{children:[lp(h),', '"small",{className:"dml-countdown",children:[lp(h),'),
              ('"warning-strip critical",children:[i.jsx(_0,{size:16})," Contrôleur indisponible : commandes désactivées."]',
               '"warning-strip critical dml-link",role:"alert",children:[i.jsx(_0,{size:16}),s?"Connexion perdue · dernier état connu":"Connexion au contrôleur…"]'),
              ('"Transfert SharePoint en attente sur CAM ",s.sync_problem_camera_slots.join(", "),". Photos conservees sur le Pi, nouvel essai automatique.",s.pending_uploads>0?" ("+s.pending_uploads+" fichier(s) en attente)":""]',
               '"SharePoint · échec d’envoi sur CAM ",s.sync_problem_camera_slots.join(", ")," · nouvel essai automatique"]'))
    before = '"Détails · courbes KIT ",h.kit_slot'
    if js.count(before) != 2:
        raise ValueError("Unexpected detail controls")
    js = js.replace(before, '"Détails · KIT ",h.kit_slot')
    html = load("index.html")
    payload = {"damocles-logo.svg":load("damocles-logo.svg")}
    for kind, body in (("js",js), ("css",load("css")+"\n"+local("lists.css"))):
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
