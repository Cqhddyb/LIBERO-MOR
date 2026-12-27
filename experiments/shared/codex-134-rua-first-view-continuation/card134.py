"""Recount the conditional first-view paths. Never add them to the policy leaderboard."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import run134 as run
from run134 import HERE, MODES, encode, host, live, need, paths, sha, skill, source, write
from vla_diag_rua_completion import completion, contrast

ROSTER = 'a6cd40e40da0441c66d8376b5ae3804de732d1cf0042cb147b2a73e99d32e225'
PILOT = '9ae549cdfd408e019e84e642e5c3e2f15059a74eb489becb79c5387ba3fa868d'


def verdict(r):
    return r['physical']['process']['terminal']['strict'],live.words(r)[3]


def delta(pairs):
    def bits(r):
        p = r['physical']['process']
        y,w = verdict(r)
        return dict(strict=y,tolerant=p['quality']['tolerant'],other_run3=p['terminal']['other_run3'],
                    confirmed_done=y and w=='DONE')
    return dict(changed_pick=sum(live.words(a)[0]!=live.words(b)[0] for a,b in pairs),
                transitions={k:paths.transitions((bits(a)[k],bits(b)[k]) for a,b in pairs)
                             for k in ('strict','tolerant','other_run3','confirmed_done')},
                declarations=contrast((verdict(a),verdict(b)) for a,b in pairs))


def panel(schedule,bank):
    original = [bank[s['parent']]['row'] for s in schedule]
    result = {}
    for m in MODES:
        items = [bank[s['paths'][m]] for s in schedule]
        rows = [item['row'] for item in items]
        need([r['key'] for r in rows]==[s['parent'] for s in schedule],'mismatched condition')
        for i in range(0,len(rows),4):
            need(len({s['inputs'][m] for s in schedule[i:i+4]})==1,'first observation changed')
            host.prefix_checks(items[i:i+4])
        compare = {}
        for fault,arm in ((False,'normal'),(True,'interrupted')):
            pairs = [(a,b) for a,b in zip(original,rows,strict=True) if a['fault'] is fault]
            compare[arm] = dict(**source.by_arm(rows,fault),vs_both=delta(pairs))
        result[m] = dict(distinct_pick_inputs=len({s['inputs'][m] for s in schedule}),
                         paths=sha(encode([s['paths'][m] for s in schedule])),metrics=host.old.parent.group(rows),
                         reporting=completion(map(verdict,rows)),**compare)
    return result


def summary(log):
    doc = run.locked()
    records,gates = log['records'],log['gates']
    need(set(log)=={'roster','records','gates'} and log['roster']==sha(encode(doc)+b'\n')==ROSTER,
         'wrong experiment')
    need(len(records)==len(doc['jobs']) and sha(encode(records[:4]))==PILOT and len(gates)==2,
         'incomplete schedule, wrong pilot or session')
    cache = run.audit(doc,records,gates)
    fresh = len(cache)-len(run.parents()[-1])
    need(fresh==sum('fresh' in c for r in records for c in r['calls']),'wrong count of model calls')
    baseline = {r['row']['key']:r for r in run.parents()[1]}
    bank = {**baseline,**{r['key']:r for r in records}}
    cases = doc['schedule']
    refs = [p for s in cases for p in s['paths'].values()]
    need(len(bank)==len(baseline)+len(records) and set(bank)==set(refs),'unmatched or duplicated paths')
    grants = [g for r in records for g in r['control']['grants']]
    return dict(version=run.VERSION,ledger=sha(encode(log)+b'\n'),roster=ROSTER,
                original_paths=len(baseline),cells=len(refs),cells_using_original=sum(k in baseline for k in refs),
                new_continuations=len(records),independent_replays=len(records),new_autonomous_episodes=0,
                sensor_captures=sum(r['control']['captures'] for r in records),
                fresh_calls=fresh,reused_later_calls=3*len(records)-fresh,
                returns=sum(g['returned'] for g in grants),actionable_returns=sum(g['can_act'] for g in grants),
                direct_blocks=sum(r['control']['direct'] is not None for r in records),
                dev=panel(cases[:8],bank),transfer=panel(cases[8:],bank))


def check():
    raw = gzip.decompress((HERE/'paths.json.gz').read_bytes())
    report = summary(json.loads(raw))
    need(sha(raw)==report['ledger'] and encode(report)+b'\n'==skill.raw(HERE/'card.json'),'card mismatch')
    return report


def display(report):
    def fmt(r):
        return str(r['n'])+'/'+str(r['d']) if r['d'] else 'NA'
    print('134 | conditional paths, not autonomous SR | new paths',report['new_continuations'],
          '| new calls',report['fresh_calls'],'| reused later',report['reused_later_calls'])
    for m,p in report['transfer'].items():
        g = p['metrics']
        print(m,'| strict normal',fmt(g['normal']['strict']),'| interrupted',fmt(g['fault']['strict']),
              '| appropriate',fmt(g['correctly_routed_release_pairs']['appropriate_both']),
              '| missed',fmt(p['reporting']['failed_if_positive']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        log,_ = run.load(args.export,run.locked())
        report = summary(log)
        raw = encode(log)+b'\n'
        need(not any(k in raw for k in (b'/home/',b'/data/',b'http:',b'https:',b'base64',b'\\')),'private metadata')
        with (HERE/'paths.json.gz').open('xb') as f:
            f.write(gzip.compress(raw,mtime=0))
        write(HERE/'card.json',report)
    display(check())
