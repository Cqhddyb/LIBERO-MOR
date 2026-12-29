"""Bind each single-group change to its original and both prior all-motion controls."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-252-rua-learned-command-fidelity'),str(HERE.parents[2]/'scripts')]
import run252 as old
from run252 import api, encode, need, read, save, sha
import vla_diag_rua_axis_codec as split

DIGEST = 'f9bd52e80fc17b74a8eb7409f87f436bc3e2ad65300a8318c89e6fc22d14daf8'
OSC = 'cfa62a0e719bc53ef0c701efa66f7b3e2272d4fca2150ec73c05bb145eba85cb'
CARD = '31659a6b799f94fb4f992769747dc3edb931a93fb7a59049f308968c56502bb5'
MODES = ('q127','q7')
AXES = ('xyz','rot')
FIRST = 8


def build(entries):
    prior,pin = old.panel.locked()
    rows = old.inventory()
    need(old.PLAN==pin and split.CUT==prior['unchanged']==120 and split.TICKS==prior['horizon']==280 and
         tuple(split.AXES)==AXES and split.SCALES==api.LEVELS and tuple(api.LEVELS)==MODES,'protocol drift')
    known = [m for name in old.SOURCES for _,m in old.panel.source.catalog(name).values()]
    commands = {m['commands'] for m in known}|{r['proof'][k] for r in rows for k in MODES}
    keys = {m['key'] for m in known}|{v for r in rows for v in r['keys'].values()}
    jobs = []
    for i,(r,e) in enumerate(zip(rows,entries,strict=True)):
        g = prior['groups'][i//2]
        need(e==dict(slot=r['slot'],source=r['source'],channels=e['channels']) and
             set(e['channels'])=={a+'_'+m for m in MODES for a in AXES},'wrong source or condition')
        for mode in MODES:
            for axis in AXES:
                digest = e['channels'][axis+'_'+mode]
                key = api.pin(dict(schema='rua-suffix-actions-v1',reset=g['reset'],goal=g['goal'],commands=digest,ticks=280))
                need(re.fullmatch('[a-f0-9]{64}',digest) and digest not in commands and key not in keys,
                     'duplicate motion: stop and reconcile previous receipt')
                commands.add(digest)
                keys.add(key)
                jobs.append(dict(index=len(jobs),row=i,slot=r['slot'],axis=axis,mode=mode,source=r['source'],
                                 parent=r['parent'],commands=digest,key=key))
    need(api.pin(entries)==DIGEST and len(jobs)==504,'changed source fingerprints')
    return dict(schema='rua-motion-factorial-v1',history=pin,control_card=CARD,osc=OSC,pilot=FIRST,
                channels=DIGEST,steps=280,cut=120,hz=20,jobs=jobs)


@lru_cache(None)
def locked():
    raw = gzip.decompress((HERE/'plan.json.gz').read_bytes())
    doc = json.loads(raw)
    rows = old.inventory()
    entries = [dict(slot=r['slot'],source=r['source'],channels={}) for r in rows]
    for j in doc['jobs']:
        entries[j['row']]['channels'][j['axis']+'_'+j['mode']] = j['commands']
    need(encode(build(entries))+b'\n'==raw,'job identity or order changed')
    return doc['jobs'],sha(raw[:-1])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--freeze':
        body = encode(build(read(Path(sys.argv[2]))))+b'\n'
        with (HERE/'plan.json.gz').open('xb') as f:
            f.write(gzip.compress(body,mtime=0))
    else:
        need(len(sys.argv)==1,'expected --freeze FILE only at registration')
    jobs,pin = locked()
    print(pin,len(jobs),api.pin(jobs[:FIRST]),api.pin(jobs[FIRST:]))
