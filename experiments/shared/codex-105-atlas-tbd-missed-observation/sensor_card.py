"""Recompute one missed-observation panel with per-sensor and intersection denominators."""
from __future__ import annotations

import argparse
from pathlib import Path

from missing import HERE, MODES, PROTOCOL, check, core, encode, locked, matched, need, read, references, save, sha, store
from run_sensor import PARTS, gate, jobs
import audit as paired


def validate(name, rows):
    expected=jobs(name)
    need(len(rows)==len(expected),'incomplete delivery')
    controls=core.control_ledger()['rows']
    for job,r in zip(expected,rows,strict=True):
        check(r,job,controls[job['reference_index']])
        paired.outcome(r)
    if name=='development':
        gate(rows)
    else:
        matched(rows)
    return rows


def export(name,folder):
    if name=='other_starts':
        validate('development',read(HERE/'development.json.gz'))
    rows=validate(name,[read(folder/('%02d.json.gz'%i)) for i in PARTS[name]])
    need(not any(t in encode(rows) for t in (b'/data/',b'/home/',b'\\\\',b'http:',b'https:')), 'private identifier')
    store(HERE/(name+'.json.gz'),rows)


def sensor_summary(rows):
    p=paired.panel(rows,effect_keys=('changed_pixels','y_mm','first_changed','max_abs_first_chunk'))
    eligible=[r['effect'] for r in rows if r['effect']['status']=='eligible']
    p['first_chunk_changed']=paired.ratio(sum(e['first_chunk_changed'] for e in eligible),len(eligible))
    p['ever_changed']=paired.ratio(sum(e['first_changed'] is not None for e in eligible),len(eligible))
    return p


def compare(rows):
    ids={r['job']['reference_index'] for r in rows}
    excluded={r['job']['reference_index'] for r in rows if r['effect']['status']!='eligible'}
    cohort=sorted(ids-excluded)
    need(len(ids)*3==len(rows),'unequal exposure')
    conditions,shared={},{}
    for mode in MODES:
        sub=[r for r in rows if r['job']['mode']==mode]
        conditions[mode]=sensor_summary(sub)
        common=[r for r in sub if r['job']['reference_index'] in cohort]
        need([r['job']['reference_index'] for r in common]==cohort,'inconsistent shared denominator')
        shared[mode]=sensor_summary(common)
    return dict(by_channel=conditions,common_indices=cohort,common=shared)


def summary(dev_only=False):
    ledgers,all_rows,panels={},[],{}
    for name in PARTS:
        if dev_only and name!='development':
            continue
        path=HERE/(name+'.json.gz')
        ledgers[name]=sha(path.read_bytes())
        rows=validate(name,read(path))
        all_rows.extend(rows)
        panels[name]=compare(rows)
    if not dev_only:
        panels['combined']=compare(all_rows)
    dispatch=[]
    for r in all_rows:
        ref=references()[r['job']['reference_index']][1]
        dispatch.append(dict(**r['job'],**r['effect'],clean=paired.outcome(ref),perturbed=paired.outcome(r)))
    return dict(protocol=PROTOCOL,complete=not dev_only,plan=sha(encode(locked())),sources=ledgers,
                scenes=1,new_cpu_replays=len(dispatch),reused_controls=len({r['reference_key'] for r in dispatch}),
                new_lockstep_cost=paired.costs(all_rows),panels=panels,dispatch=dispatch)


def recount(dev_only=False,*,write=False):
    card=summary(dev_only)
    path=HERE/('development_card.json' if dev_only else 'card.json')
    if write:
        save(path,card)
    need(path.read_bytes().replace(b'\r\n',b'\n')==encode(card)+b'\n','card mismatch')
    return card


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dev',action='store_true')
    ap.add_argument('--export',type=Path)
    a=ap.parse_args()
    if a.export:
        export('development' if a.dev else 'other_starts',a.export)
    doc=recount(a.dev,write=bool(a.export))
    print(doc['sources'],doc['new_lockstep_cost'])
    for group,v in doc['panels'].items():
        print(group,'common',len(v['common_indices']))
        for name,p in v['by_channel'].items():
            print(name,'eligible',p['eligible'],'/',p['dispatched'],p['reasons'],p['eligible_effect'])
            print('  first chunk',p['first_chunk_changed'],'strict',p['matched']['strict'],'tolerant',p['matched']['tolerant'])
