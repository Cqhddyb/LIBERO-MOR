"""Lock the delay, full gripper values and prefix state commitments before evaluation."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-279-rua-early-return')]
import run279 as parent
from run279 import early,axes,old,api,encode,need,read,save,sha
import vla_diag_rua_grace as grace

MANIFEST = '2fc541fbb5cc26f58619c023645515413c98f7d4797a3194afe8b410f68201e5'
FIELDS = ('parent','opening','commands','states','prefix','gripper')


def build(signals):
    need(api.pin(signals)==MANIFEST and grace.DELAY==20,'changed signals or time')
    immediate,rows = parent.registry()
    prev = json.loads(gzip.decompress((parent.HERE/'plan.json.gz').read_bytes()))
    need(api.pin(prev)==parent.PLAN,'unbound immediate returns')
    groups = old.panel.locked()[0]['groups']
    parents = [m for name in old.SOURCES for _,m in old.panel.source.catalog(name).values()]
    changes = axes.registry()[0]+immediate
    commands = {m['commands'] for m in parents}|{j['commands'] for j in changes}
    commands.update(r['proof'][m] for r in rows for m in old.MODES)
    keys = {m['key'] for m in parents}|{j['key'] for j in changes}|{k for r in rows for k in r['keys'].values()}
    paths,jobs,lead = [],[],{}
    for i,(r,s) in enumerate(zip(rows,signals,strict=True)):
        j = prev['paths'][2*i]
        t = s['opening']
        need(s['parent']==r['parent']==j['parent'] and set(s)==set(FIELDS) and j['mode']=='command'
             and j['trigger']==t and all(re.fullmatch('[0-9a-f]{64}',s[k]) for k in FIELDS if k!='opening'),
             'unbound command source')
        stop = t+20 if t is not None and t<=260 else None
        record = dict(row=i,slot=r['slot'],source=r['source'],trigger=stop,**s)
        if stop is None or stop==280:
            need(s['commands']==s['prefix']==r['proof']['original'],'changed continuation')
            record['reuse'] = r['physical']
        else:
            g = groups[i//2]
            key = api.pin(dict(schema='rua-suffix-actions-v1',reset=g['reset'],goal=g['goal'],commands=s['commands'],ticks=280))
            need(s['commands'] not in commands and key not in keys,'existing motion: stop and reconcile')
            commands.add(s['commands']);keys.add(key)
            lead.setdefault(r['source'],key)
            record['key'] = key
            jobs.append(key)
        paths.append(record)
    need(len(paths)==126 and len(jobs)==102 and len(lead)==2,'changed workload')
    return dict(schema='rua-one-second-grace-v1',manifest=MANIFEST,parent=parent.PLAN,delay=20,steps=280,hz=20,
                pilot=2,paths=paths,order=sorted(jobs,key=lambda key:key not in lead.values()))


@lru_cache(None)
def locked():
    raw = gzip.decompress((HERE/'plan.json.gz').read_bytes())
    doc = json.loads(raw)
    signals = [{k:r[k] for k in FIELDS} for r in doc['paths']]
    need(encode(build(signals))+b'\n'==raw,'plan drift')
    by_key = {j['key']:j for j in doc['paths'] if 'key' in j}
    return [by_key[k] for k in doc['order']],api.pin(doc)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--freeze':
        result = build(read(Path(sys.argv[2])))
        with (HERE/'plan.json.gz').open('xb') as f:
            f.write(gzip.compress(encode(result)+b'\n',mtime=0))
    else:
        need(len(sys.argv)==1,'invalid invocation')
    jobs,pin = locked()
    print(pin,len(jobs),[(j['row'],j['opening'],j['trigger']) for j in jobs[:2]])
