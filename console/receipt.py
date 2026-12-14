"""Receipt adapter. A missing proof always leaves the queue entry pending."""
import hashlib
import struct
import subprocess
from pathlib import Path
from urllib.parse import quote

BINARY = Path.home() / ".local/lib/dama-lite/dml-receipt-v1"
BINARY_SHA = "BINARY_SHA_HERE"
BASE = "https://graph.microsoft.com/v1.0"


class ReceiptError(RuntimeError):
    pass


def compare(content, response):
    if not content:
        raise ReceiptError("Fichier local vide")
    if hashlib.sha256(BINARY.read_bytes()).hexdigest() != BINARY_SHA:
        raise ReceiptError("Contrôleur d'intégrité non conforme")
    with subprocess.Popen([str(BINARY)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, close_fds=True) as process:
        try:
            sink = process.stdin
            sink.write(struct.pack("<Q", len(content)))
            view = memoryview(content)
            offset = 0
            for chunk in response.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                end = offset + len(chunk)
                if end > len(content) or len(chunk) > 65536:
                    raise ReceiptError("Longueur distante incohérente")
                sink.write(struct.pack("<I", len(chunk)))
                sink.write(view[offset:end])
                sink.write(chunk)
                offset = end
            sink.close()
            rc = process.wait(timeout=10)
            if rc not in (0, 2) or offset != len(content):
                raise ReceiptError("Lecture distante incomplète")
            return rc == 0
        except BaseException:
            process.kill()
            raise


def deliver(request, drive, folder, name, content, mime):
    """Use one stable path. Never replace different image bytes on a retry."""
    if not content:
        raise ReceiptError("Fichier local vide")
    esc = lambda value: quote(value, safe="")
    items = BASE + "/drives/" + esc(drive) + "/items/"
    url = items + esc(folder) + ":/" + esc(name)

    def verify(item):
        if (item.get("name") != name or not item.get("id") or not item.get("eTag")
                or item.get("parentReference", {}).get("id") != folder or "file" not in item):
            raise ReceiptError("Destination distante inattendue")
        if item.get("size") != len(content):
            return False
        link = items + esc(item["id"])
        with request("GET", link + "/content", stream=True) as net:
            if not compare(content, net):
                return False
        latest = request("GET", url)
        if latest.get("id") != item["id"] or latest.get("eTag") != item["eTag"]:
            raise ReceiptError("Fichier distant modifié pendant la vérification")
        return True

    previous = request("GET", url, optional=True)
    if previous is not None:
        if verify(previous):
            return "existing"
        if name.endswith(".png"):
            raise ReceiptError("Image distante différente, copie locale conservée")
        # Previously generated reports are versioned in place by the application.
        result = request("PUT", items + esc(previous["id"]) + "/content", data=content,
                         content_type=mime, match=previous["eTag"])
    else:
        result = request("PUT", url + ":/content?@microsoft.graph.conflictBehavior=fail",
                         data=content, content_type=mime)
    if not verify(result):
        raise ReceiptError("Échec du contrôle de la copie SharePoint")
    return "verified"
