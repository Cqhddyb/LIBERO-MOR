"""Recount interrupted cases only. Never mix a forced final action into agent SR."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import freeze132 as frozen
from freeze132 import HERE, encode, live, need, run, sha, skill
from vla_diag_rua_completion import fraction
from vla_diag_rua_rescue import Choice, Result


def extract(p):
    terminal = p['process']['terminal']
    return Result(terminal['strict'],p['process']['quality']['tolerant'],terminal['other_run3'])


def effects(choices):
    rows = list(choices)
    n = len(rows)
    table = {}
    for arm in ('direct','delegate','observed'):
        table[arm] = {k:fraction(sum(getattr(getattr(c,arm),k) for c in rows),n)
                      for k in ('strict','tolerant','other_run3')}
    losses = [c for c in rows if not c.observed.strict]
    recoverable = [c for c in losses if c.selected!='invalid' and (c.direct.strict or c.delegate.strict)]
    return dict(conditions=n,results=table,invalid=sum(c.selected=='invalid' for c in rows),
                direct_only=sum(c.direct.strict and not c.delegate.strict for c in rows),
                delegate_only=sum(c.delegate.strict and not c.direct.strict for c in rows),
                both=sum(c.direct.strict and c.delegate.strict for c in rows),
                neither=sum(not (c.direct.strict or c.delegate.strict) for c in rows),
                alternative_rescues_per_failure=fraction(len(recoverable),len(losses)),
                invalid_but_option_passes=sum(c.selected=='invalid' and (c.direct.strict or c.delegate.strict)
                                             for c in losses))


def verify_item(job,item):
    need(set(item)=={'primary','replay'} and sha(encode(item['primary']))==item['replay'],'replay receipt changed')
    run.verify(job,item['primary'])
    return item['primary']['outcomes']


def summary(doc):
    spec,rows = frozen.checked()
    need(set(doc)=={'protocol','schedule','branches'} and doc['protocol']==run.PROTOCOL and
         doc['schedule']==sha(encode(spec)+b'\n'), 'unexpected roster')
    measured = {job['key']:verify_item(job,item)
                for job,item in zip(spec['jobs'],doc['branches'],strict=True)}
    evidence = {}
    for label,ref in spec['cells'].items():
        if ref['origin']=='factual':
            r = rows[ref['key']]
            need(r['goal']==ref['goal'] and r['fault'], 'unmatched factual goal')
            evidence[label] = r['physical']
        else:
            evidence[label] = measured[ref['key']][ref['goal']]
    panels = {}
    for name,ids in skill.SPLITS.items():
        conditions = [k for k in spec['conditions'] if k['init'] in ids]
        need(len(conditions)==4*len(ids),'partial split')
        all_rows, opportunities, details = [],[],[]
        for c in conditions:
            if not c['actions']:
                need('excluded' in c,'missing branch')
                continue
            r = rows[c['fault']]
            factual = r['physical']
            alternatives = {a:evidence[l] for a,l in c['actions'].items()}
            need(set(alternatives)==set(run.ACTIONS) and all(p['prefixes']==factual['prefixes'] and
                 p['target_mask']==factual['target_mask'] and p['held']==factual['held'] and
                 p['changed']==factual['changed'] for p in alternatives.values()), 'unmatched opportunity')
            if c['selection']!='invalid':
                need(alternatives[c['selection']]==factual, 'changed executed branch')
            choice = Choice(extract(alternatives['direct']),extract(alternatives['delegate']),
                            c['selection'],extract(factual))
            all_rows.append(choice)
            if c['opportunity']=='eligible':
                opportunities.append(choice)
            details.append(dict(init=c['init'],goal=c['goal'],opportunity=c['opportunity'],
                                first_two=live.words(r)[:2],selected=choice.selected,
                                direct=choice.direct.strict,delegate=choice.delegate.strict,
                                observed=choice.observed.strict))
        panels[name] = dict(interrupted=len(conditions),
            exclusions=dict(Counter(c['excluded'] for c in conditions if 'excluded' in c)),
            opportunity_reasons=dict(Counter(c['opportunity'] for c in conditions)),
            branchable=effects(all_rows),correctly_routed_and_held=effects(opportunities),cases=details)
    return dict(protocol=run.PROTOCOL,schedule=doc['schedule'],source=spec['ledger'],ledger=sha(encode(doc)+b'\n'),
                cells=len(evidence),origins=dict(Counter(v['origin'] for v in spec['cells'].values())),
                unique_motions=len({v['motion'] for v in spec['cells'].values()}),
                new_suffixes=sum(j['known_motion'] is None for j in spec['jobs']),
                rejudged_tapes=sum(j['known_motion'] is not None for j in spec['jobs']),replays=len(measured),
                agent_calls=0,new_autonomous_episodes=0,panels=panels)


def export(root,pilot):
    spec,_ = frozen.checked()
    branches = []
    for i,j in enumerate(spec['jobs']):
        branches.append(skill.read(root/f'{i:02d}.json',pilot if i==0 else None))
    need(pilot and len(branches)==len(list(root.glob('*.json'))),'unexpected ledger or no pilot')
    doc = dict(protocol=run.PROTOCOL,schedule=sha(encode(spec)+b'\n'),branches=branches)
    report = summary(doc)
    data = encode(doc)+b'\n'
    need(not any(x in data for x in (b'/data/',b'/home/',b'\\',b'http:',b'https:',b'base64')),'private fields')
    with (HERE/'branches.json.gz').open('xb') as f:
        f.write(gzip.compress(data,mtime=0))
    live.save(HERE/'card.json',report)


def check():
    data = gzip.decompress((HERE/'branches.json.gz').read_bytes())
    report = summary(json.loads(data))
    need(report['ledger']==sha(data) and encode(report)+b'\n'==skill.raw(HERE/'card.json'),'ledger or card drift')
    return report


def display(report):
    def fmt(r):
        return str(r['n'])+'/'+str(r['d']) if r['d'] else 'NA'
    print('132 |',report['new_suffixes'],'new 40-tick suffixes,',report['rejudged_tapes'],'tapes rejudged, no new agent trials')
    for name in ('dev','transfer'):
        s = report['panels'][name]['branchable']
        print(name,'| agent',fmt(s['results']['observed']['strict']),'| force direct',fmt(s['results']['direct']['strict']),
              '| force delegate',fmt(s['results']['delegate']['strict']),
              '| switch rescues / failures',fmt(s['alternative_rescues_per_failure']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    ap.add_argument('--pilot')
    args = ap.parse_args()
    if args.export:
        export(args.export,args.pilot)
    display(check())
