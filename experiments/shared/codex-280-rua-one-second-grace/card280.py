"""Recount every original, immediate and delayed endpoint and verify a second reader."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit280 as audit
from audit280 import HERE,PLAN,digest,need,read
import vla_diag_rua_timing_panel as timing


def calculate():
    groups,seal = audit.evidence()
    results = {}
    for name,rows in groups.items():
        need(len(rows)==len({j['slot'] for j,*_ in rows})==63,'incomplete panel')
        data = [(j['opening'],a['process'],b['process'],c['process']) for j,a,b,c in rows]
        results[name] = timing.panel(data)
    return dict(schema='rua-grace-results-v1',plan=PLAN,receipts=seal,steps=280,hz=20,delay=20,
                original_score=None,excluded_pairs=5,starts=63,new_policy_calls=0,new_controls=102,
                verified_returns=102,by_source=results)


def verify(write=False):
    results = calculate()
    raw = subprocess.check_output([sys.executable,'-B','-I','-S',str(HERE/'independent280.py')])
    need(digest(json.loads(raw))==digest(results),'standalone count disagrees')
    path = HERE/'card.json'
    if write:
        with path.open('xb') as f:
            f.write(json.dumps(results,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n')
    need(digest(read(path))==digest(results),'changed results')
    return results


def display(results):
    print('280 | 63 shared starts, 280 ticks | continue / opening / opening + 20 | fixed actions, no new inference')
    for name,report in results['by_source'].items():
        info = report['all']
        bits = info['paired']['strict']['patterns']
        print(name,tuple(info['arms'][k]['strict'] for k in timing.ARMS),'| restored',bits['101'],'of',
              bits['100']+bits['101'],'| lost all-prior wins',bits['110'],'| strict pattern counts',bits)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    card = verify(parser.parse_args().write)
    print(digest(card))
    display(card)
