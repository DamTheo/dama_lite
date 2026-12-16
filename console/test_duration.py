"""Offline SQLite and scheduler deadline regression checks."""
import ast,sys,tempfile,types,importlib.util
from pathlib import Path
from datetime import datetime,timedelta,timezone
base=Path(sys.argv[1])
candidate=Path(sys.argv[2])
pkg=types.ModuleType("dama_lite");pkg.__path__=[str(candidate/"backend/dama_lite"),str(base/"backend/dama_lite")]
sys.modules["dama_lite"]=pkg
from dama_lite.duration import require_duration,hours
from dama_lite.store import Store
for bad in (True,False,0,-1,1.5,"8",None,10000):
    try: require_duration(bad)
    except ValueError: pass
    else: raise AssertionError(bad)
tree=ast.parse((candidate/"backend/dama_lite/sessions.py").read_text(encoding="utf-8"))
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="reached_duration_limit")
ns=dict(datetime=datetime,hours=hours)
exec(compile(ast.Module(body=[fn],type_ignores=[]),"scheduler","exec"),ns)
start=datetime(2026,1,1,tzinfo=timezone.utc)
for h in (1,8,9,24,9999):
    test=dict(created_at=start.isoformat(),duration_hours=h)
    assert not ns["reached_duration_limit"](test,start+timedelta(hours=h,seconds=-1))
    assert ns["reached_duration_limit"](test,start+timedelta(hours=h))
assert ns["reached_duration_limit"]({"created_at":start.isoformat()},start+timedelta(hours=8))
with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    old=types.ModuleType("dama_lite.old_store");old.__package__="dama_lite"
    exec(compile((base/"backend/dama_lite/store.py").read_text(encoding="utf-8"),"old_store","exec"),old.__dict__)
    st=old.Store(p)
    a=st.new_test("OLD",1,"fake",None)
    st._db.close()
    st=Store(p)
    assert st.tests()[0]["duration_hours"]==8
    for n,h in enumerate((1,8,12,24)):
        t=st.new_test("DEMO"+str(n),2,"fake",None,duration_hours=h)
        assert t["duration_hours"]==h
    rows={t["name"]:t["duration_hours"] for t in st.tests()}
    st._db.close()
    st=Store(p)
    assert {t["name"]:t["duration_hours"] for t in st.tests()}==rows
    st._db.close()
print("PASS validation, deadline boundaries, independent durations, migration and restart persistence")
