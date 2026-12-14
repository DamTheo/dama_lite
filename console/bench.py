import psutil,time,json,sys,urllib.request
from pathlib import Path
assert sys.argv[1] in ('before','after')
def request(path):
    t=time.monotonic()
    with urllib.request.urlopen('http://127.0.0.1:8765/'+path,timeout=4) as f: b=f.read()
    return len(b),round(1000*(time.monotonic()-t),3),b
def snap():
    out={}
    for p in psutil.process_iter(['name','pid','memory_info','cpu_times']):
        z=p.info
        if z['name'] in ('chromium','python3','dml-guard'):
            out[p.pid]=(z['name'],z['memory_info'].rss/2**20,sum(z['cpu_times'][:2]))
    return out
def temp():return int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000
def bench():
    t0=temp()
    psutil.cpu_percent()
    a=snap(); t=time.monotonic();time.sleep(30); b=snap()
    wall=time.monotonic()-t
    out={'wall':round(wall,2),'cpu_total':psutil.cpu_percent(),'temp':[t0,temp()]}
    for proc in ('chromium','python3'):
        ids=[i for i in b if i in a and b[i][0]==proc]
        out[proc]={'count':len(ids),'rss_MiB_sum':round(sum(b[i][1] for i in ids),1),'cpu_1core':round(sum(b[i][2]-a[i][2] for i in ids)*100/wall,2)}
    for path in ('','api/status'):
        r=[request(path) for _ in range(25)]
        times=sorted(d[1] for d in r)
        out[path or 'index']={'bytes':r[-1][0],'med_ms':times[12],'p95_ms':times[23]}
    state=json.loads(r[-1][2])
    assert not state['tests'] and not state['kit_preparations']
    out.update(available=sum(c['connected'] for c in state['cameras']),pending=state['pending_uploads'],thermal_ok=not state['thermal']['fault'])
    print(json.dumps(out))
bench()
