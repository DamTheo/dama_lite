"""Build the narrowly scoped KYROS status adapter from pinned source and runtime."""
from hashlib import sha256
from pathlib import Path
import re
import sys

INPUTS = {
    "mjs": "b5e99bcfaa23dacd7c12ea0f40365dc768672a29435b4bedcc2dfda64ea71fe2",
    "ts": "c0ee869e8a5c7847fdb83ff8cb9f914a5fc37c8f0abb862556fe4d6e88f9dd38",
}
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?"
PROBE = '''
def installed_version(path):
    import re
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
            return None
        release = json.loads(path.read_text(encoding="utf-8"))
        version = release["version"]
        if (len(version) <= 80 and re.fullmatch(r"@VERSION@", version)
                and re.fullmatch(r"[a-f0-9]{64}", release["sha256"])):
            return version
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None

version = installed_version(pathlib.Path.home() / "dama-lite-staging/ui/dist/.kyros-ui-release.json")
'''.replace("@VERSION@", VERSION)


def replace(text, old, updated):
    if text.count(old) != 1:
        raise ValueError(f"Expected a single {old!r}")
    return text.replace(old, updated)


def update(data, kind):
    if sha256(data).hexdigest() != INPUTS[kind]:
        raise ValueError("Unexpected status module")
    newline = "\r\n" if b"\r\n" in data else "\n"
    text = data.decode().replace("\r\n", "\n")
    text = replace(text, 'elif not thermal["ready"] or connected != len(cameras):',
                   '''elif (not thermal["ready"] or not cameras or connected != len(cameras)
      or status.get("sharepoint_configured") is False
      or status.get("sync_problem_camera_slots")
      or any(camera.get("health") == "fault" for camera in cameras)):
'''.rstrip())
    start = text.index("revision, dirty = None, False")
    end = text.index("print(json.dumps({", start)
    old = text[start:end]
    # The Git tree predates the signed distribution. Only query Git on legacy devices.
    fallback = "\n".join("    "+s for s in old.splitlines()[1:] if s)
    text = replace(text, old, PROBE + "revision, dirty = None, False\nif version is None:\n"+fallback+"\n\n")
    text = replace(text, '"modifie": dirty', '"modifie": dirty,\n    "versionPaquet": version')
    indent, z = ("    ", "z.") if kind == "ts" else ("\t", "")
    field = f"modifie: {z}boolean()"
    text = replace(text, field, f"versionPaquet: {z}string().max(80).regex(/^{VERSION}$/).nullable(),\n{indent}{field}")
    start = text.index("const version = r.revision")
    end = text.index(";", start)
    fallback_version = text[start+len("const version = "):end]
    text = text[:start] + "const version = r.versionPaquet ?? ("+fallback_version+")"+text[end:]
    return text.replace("\n", newline).encode()


def probe(text):
    return re.search(r"sonde = String\.raw\x60(.*?)\x60;", text, re.S)[1]


if __name__ == "__main__":
    root = Path(sys.argv[1])
    modules = []
    for kind in INPUTS:
        output = root / ("collector.after."+kind)
        data = update((root / ("collector.before."+kind)).read_bytes(), kind)
        output.write_bytes(data)
        modules.append(probe(output.read_text(encoding="utf-8")))
        print(kind, sha256(data).hexdigest())
    if modules[0] != modules[1]:
        raise ValueError("Mismatched collectors")
    compile(modules[0], "status", "exec")
    (root / "probe.py").write_bytes(modules[0].encode())
