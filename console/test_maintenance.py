"""Run on the Pi, against the installed guard with an isolated DB and fake systemctl."""
from pathlib import Path
import tempfile
import runpy
import sqlite3
import json

guard = runpy.run_path("/usr/local/libexec/kyros-dama-lite-reboot")
sha = "a"*64
events=[]
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    version = root/"installed"
    version.write_text(json.dumps({"sha256":"b"*64}))
    db = root/"jobs.db"
    with sqlite3.connect(db) as conn:
        conn.executescript("""
        create table tests (state text, duration int);
        insert into tests values ('running',1),('running',2),('running',24);
        create table images (uploaded int);
        insert into images values (0);
        """)
    def check(**extra):
        state = dict(power="on", thermal={"fault":None}, cameras=[{"active_test":False}]*8)
        state.update(extra)
        return guard["redemarrer"](sha,db,version,lambda:state,
                lambda args,limit:events.append(args[0]),lambda:True,lambda op,hash:hash==sha)
    for duration in [1,2,24]:
        assert check()=="ATTENTE" and not events
        with sqlite3.connect(db) as conn:
            conn.execute("update tests set state='stopped' where duration=?",(duration,))
    assert check()=="ATTENTE" and not events
    with sqlite3.connect(db) as conn:
        conn.execute("update images set uploaded=1")
    for guard_state in (dict(kit_preparations=[1]),dict(pending_uploads=1),
                        dict(thermal={"fault":"unavailable"}),dict(cameras=[{"active_test":True}])):
        assert check(**guard_state)=="ATTENTE" and not events
    assert check()=="DEMANDE" and events==["stop","reboot"]
    print("PASS 3 overlapping jobs, last long job, queue, preparation, fault, second activity, one dispatch")
