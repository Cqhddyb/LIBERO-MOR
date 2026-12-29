"""Bind every scheduled path, including no-op paths, before simulation."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-268-rua-motion-channel-factorial'),str(HERE.parents[2]/'scripts')]
import run268 as axes
from run268 import old,api,encode,need,read,save,sha
import vla_diag_rua_early_return as early

MANIFEST = 'ef6704938200ecb609dcf62083823e21d150885723b76cdbf20af0a4388ef1e3'


def build(signals):
    need(api.pin(signals)==MANIFEST,'changed signals')
    groups = old.panel.locked()[0]['groups']
    changes,rows = axes.registry()
    parents = [m for name in old.SOURCES for _,m in old.panel.source.catalog(name).values()]
    commands = {m['commands'] for m in parents}|{j['commands'] for j in changes}
    commands.update(r['proof'][mode] for r in rows for mode in old.MODES)
    keys = {m['key'] for m in parents}|{j['key'] for j in changes}|{k for r in rows for k in r['keys'].values()}
    paths,jobs,lead = [],[],{}
    for i,(r,reading) in enumerate(zip(rows,signals,strict=True)):
        g = groups[i//2]
        need(reading['parent']==r['parent'] and set(reading)=={'parent','signals'},'unbound parent')
        for mode,s in zip(early.MODES,reading['signals'],strict=True):
            t = s['trigger']
            need(set(s)=={'trigger','commands','states','prefix','gripper'} and
                 all(re.fullmatch('[0-9a-f]{64}',s[k]) for k in s if k!='trigger') and
                 (t is None or type(t) is int and (6 if mode=='command' else 10)<=t<=280),'invalid signal')
            record = dict(row=i,parent=r['parent'],slot=r['slot'],source=r['source'],mode=mode,**s)
            if t is None or t==280:
                need(s['commands']==s['prefix']==r['proof']['original'],'unconfirmed no-op')
                record['reuse'] = r['physical']
            else:
                key = api.pin(dict(schema='rua-suffix-actions-v1',reset=g['reset'],goal=g['goal'],
                                   commands=s['commands'],ticks=280))
                need(s['commands'] not in commands and key not in keys,'duplicate motion: reconcile before issuing')
                commands.add(s['commands']); keys.add(key)
                lead.setdefault((r['source'],mode),key)
                record.update(key=key)
                jobs.append(record)
            paths.append(record)
    need(len(paths)==252 and len(jobs)==126 and len(lead)==4,'different trigger roster')
    order = sorted(jobs,key=lambda j:j['key'] not in lead.values())
    return dict(schema='rua-early-return-v1',manifest=MANIFEST,history=old.PLAN,axes=axes.PLAN,
                pilot=4,steps=280,hz=20,paths=paths,order=[j['key'] for j in order])


@lru_cache(None)
def locked():
    raw = gzip.decompress((HERE/'plan.json.gz').read_bytes())
    doc = json.loads(raw)
    signals = [dict(parent=a['parent'],signals=[{k:r[k] for k in ('trigger','commands','states','prefix','gripper')}
                    for r in (a,b)]) for a,b in zip(doc['paths'][::2],doc['paths'][1::2],strict=True)]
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
    print(pin,len(jobs),[(j['row'],j['mode']) for j in jobs[:4]])
