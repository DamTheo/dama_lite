"""Assemble the signed-update input from a verified local release (never publish it)."""
import argparse
import hashlib
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).parent
ORIGINAL = "ca7993a359b1d4c16eedfdaadbe698366949e0766a672b2e587cbea8652f078b"


def adapter(source):
    if hashlib.sha256(source).hexdigest() != ORIGINAL:
        raise ValueError("SharePoint baseline differs from 0.2.0-rapports.3")
    text = source.decode("utf8")

    def change(a,b):
        nonlocal text
        if text.count(a) != 1:
            raise ValueError(a)
        text = text.replace(a,b)

    change("from .config import SharePointConfig",
           "from .config import SharePointConfig\nfrom .receipt import deliver")
    change('content_type: str = "image/png"):', '''content_type: str = "image/png", optional=False, stream=False, match=None):''')
    change('if json_body is not None:', '''if match:
                headers["If-Match"] = match
            if json_body is not None:''')
    change('timeout=(10, 60),','timeout=(10, 60), stream=stream,')
    change('if response.status_code == 401 and attempt == 0:', '''if optional and response.status_code == 404:
                response.close()
                return None
            if response.status_code == 401 and attempt == 0:
                response.close()''')
    change('if response.status_code == 409:', '''if response.status_code == 409:
                response.close()''')
    change('f"Graph HTTP {response.status_code}: {response.text[:400]}"','f"Graph HTTP {response.status_code}"')
    change('if not response.ok:', '''if not response.ok:
                response.close()''')
    change('return response.json() if response.content else {}', '''if stream:
                return response
            return response.json() if response.content else {}''')
    change('f"Réseau Graph indisponible : {exc}"','"Réseau Graph indisponible"')
    # Keep the existing logical call boundary. Raw HTTP exchanges live below it.
    change("from urllib.parse import quote", "from urllib.parse import quote, unquote")
    change("    def _request(self, method:", '''    def _request(self, method: str, url: str, *, json_body=None, data=None,
                 content_type: str = "image/png"):
        if method != "PUT":
            return self._exchange(method, url, json_body=json_body, data=data, content_type=content_type)
        prefix = BASE + "/drives/" + quote(self.cfg.drive_id, safe="") + "/items/"
        resource = url.removeprefix(prefix)
        parts = re.fullmatch(r"([^/:]+):/([^/:]+):/content", resource)
        if resource == url or not parts or not isinstance(data, bytes):
            raise SharePointError("Chemin de transfert invalide")
        folder, name = map(unquote, parts.groups())
        if not name or "/" in name or chr(92) in name or "/" in folder:
            raise SharePointError("Chemin de fichier invalide")
        return deliver(self._exchange, self.cfg.drive_id, folder, name, data, content_type)

    def _exchange(self, method:''')
    if text.count('self._request(\n            "PUT",') != 3:
        raise ValueError("Unexpected upload methods")
    text = text.replace('self._request(\n            "PUT",', 'return self._request(\n            "PUT",')
    text = text.replace('filename: str, content: bytes) -> None:', 'filename: str, content: bytes) -> str:')
    change('content = Path(item["path"]).read_bytes()', '''path = Path(item["path"])
                    original = path.stat()
                    content = path.read_bytes()
                    if len(content) != item["byte_size"] or not content:
                        raise SharePointError("Taille du fichier local incohérente")''')
    change('self.store.mark_uploaded(item["id"])','''current = path.stat()
                    if (original.st_dev, original.st_ino, original.st_size, original.st_mtime_ns) != (
                            current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns):
                        raise SharePointError("Fichier local modifié pendant le transfert")
                    self.store.mark_uploaded(item["id"])''')
    change('Path(item["path"]).unlink(missing_ok=True)', '''if path.stat().st_ino == original.st_ino:
                                path.unlink(missing_ok=True)''')
    change('LOG.warning("Envoi SharePoint reporté (%s) : %s", item["filename"], exc)',
           '''reason = type(exc).__name__
                    if isinstance(exc, (SharePointError, ReceiptError)):
                        reason = str(exc)[:160]
                    LOG.warning("Envoi SharePoint reporté : %s", reason)''')
    change('from .receipt import deliver','from .receipt import deliver, ReceiptError')
    change('item["id"], int(item["attempts"]) + 1, str(exc)','item["id"], int(item["attempts"]) + 1, reason')
    change('LOG.info("Fichier synchronise : %s", item["filename"])',
           'LOG.info("Envoi vérifié (%d octets)", len(content))')
    return text.encode()


def assemble(base, binary_hash, ui_only=False):
    if not re.fullmatch("[0-9a-f]{64}", binary_hash):
        raise ValueError("Expected receipt executable hash")
    backend = "backend/dama_lite/"
    payload = {backend+"sharepoint.py":adapter((base/backend/"sharepoint.py").read_bytes()),
               backend+"receipt.py":(HERE/"receipt.py").read_bytes().replace(b"BINARY_SHA_HERE",binary_hash.encode())}
    html=(base/"dist/index.html").read_bytes()
    for rel in ["index.html","damocles-logo.svg"] + re.findall(r'"/(assets/[a-zA-Z0-9.-]+)"', html.decode()):
        payload["dist/"+rel]=(base/"dist"/rel).read_bytes()
    assert len(payload)==6
    output = base/("console.zip" if ui_only else "release.zip")
    with ZipFile(output,"w") as archive:
        for name,content in sorted(payload.items()):
            if ui_only and not name.startswith("dist/"):
                continue
            if name.endswith(".py"):
                compile(content,name,"exec")
            info=ZipInfo(name)
            info.external_attr=0o100644 << 16
            archive.writestr(info, content, compress_type=ZIP_DEFLATED,compresslevel=9)
    print(hashlib.sha256(output.read_bytes()).hexdigest())


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("base",type=Path)
    cli.add_argument("binary_hash")
    cli.add_argument("--ui-only",action="store_true")
    args=cli.parse_args()
    assemble(args.base,args.binary_hash,args.ui_only)
