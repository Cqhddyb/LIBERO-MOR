"""Audit reconstruction counts, with optional byte-for-byte verification of generated inputs."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-181-rua-tray-held-object')]
import vla_diag_rua_tray_rebuild as b
import card181 as worker
from card181 import encode, need, session, sha, skill

PILOT = 'f92c12883d6713a1b4c7518a22dae519ccf2b80d4647248b5bea0ab0784840d6'
ALL = 'ce61ecad55a0d6ce5508820881a7e4ddc53a97da6fd0292319f110a5ef592e8e'


def recount(folder=None):
    first = skill.read(HERE/'pilot.json',PILOT)
    doc = skill.read(HERE/'complete.json',ALL)
    need(encode(doc)==encode(b.summary(doc['rows'],False)) and
         encode(first)==encode(b.summary([doc['rows'][i] for i in b.PAIR],True)),'prefix report changed')
    evidence = {}
    for row in doc['rows']:
        s,_,_,_ = b.reference()[row['slot']]
        key = tuple(s['rgb'])
        need(key not in evidence and row['index']==s['index'],'missing distinct held view')
        evidence[key] = row['packets'][-1]
    spec = worker.panel.frozen()[0]
    images = session.images(folder) if folder else None
    packets = {}
    calls = 0
    a,z = worker.load()
    for m in worker.x.MODELS:
        for part,d in [('pilot',a[m]),('rest',z[m])]:
            session.verify(m,part,d,images)
            for r in d['rows']:
                key = r['question']
                q = spec['inputs'][key]
                pair = tuple(q['rgb'])
                need(pair in evidence and pair==tuple(b.reference()[q['index']][0]['rgb']) and
                     packets.setdefault(key,r['packet'])==r['packet'],'unbound decision')
                calls += 1
    need(set(packets)==set(session.keys('pilot')+session.keys('rest')) and
         len(set(packets.values()))==len(packets)==216 and calls==432,'missing or repeated packet')
    return dict(ledger=ALL,pilot=PILOT,questions=worker.x.PIN,packets=sha(encode(packets)),
                verified_prefixes=len(evidence),rebuilt_inputs=len(packets),existing_calls=calls,
                new_calls=0,new_policy_episodes=0)


def check(folder=None):
    report = recount(folder)
    need(encode(report)==encode(skill.read(HERE/'checks.json')),'published input bindings changed')
    return report


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--packets',type=Path,help='generated packet directory; omitted for a public receipt audit')
    options = ap.parse_args()
    print('Byte-level check' if options.packets else 'Receipt check only',check(options.packets))
