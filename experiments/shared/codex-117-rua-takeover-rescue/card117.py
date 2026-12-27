"""Recompute missing-action evidence and policy-conditional scores from small receipts."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import freeze117 as frozen
from freeze117 import HERE, encode, need, run, sha, write
from exam116 import parent
from vla_diag_rua_rescue import Choice, Pair, Result, score


def extract(p):
    t = p['process']['terminal']
    return Result(t['strict'],p['process']['quality']['tolerant'],t['other_run3'])


def summary(doc):
    spec,rows = frozen.check()
    need(set(doc)=={'protocol','frozen','branches'} and doc['protocol']==run.PROTOCOL and
         doc['frozen']==sha(encode(spec)+b'\n'),'changed manifest')
    missing = {}
    for job,item in zip(spec['jobs'],doc['branches'],strict=True):
        primary = item['primary']
        run.verify(job,primary)
        need(item['replay']==sha(encode(primary)),'replay mismatch')
        missing[job['key']] = primary['outcomes']
    cells = {}
    for label,ref in spec['evidence'].items():
        if ref['origin']=='117':
            p = missing[ref['key']][ref['goal']]
        else:
            p = rows[ref['key']]['physical']
            need(ref['replay']==sha(encode(p)),'old evidence changed')
        cells[label] = p
    profiles,contrast = {},[]
    labels = spec['conditions']
    for mode in ('alias','literal'):
        pairs = []
        for a,b in zip(labels[::2],labels[1::2],strict=True):
            normal,fault = rows[a[mode]],rows[b[mode]]
            eligible = parent.release_forks.reason(normal,fault)=='eligible'
            choices = []
            for c,r in ((a,normal),(b,fault)):
                arms = {action:cells[label] for action,label in c['buttons'].items()}
                selection = frozen.enacted(r) or 'invalid'
                need(all(p['prefixes']==r['physical']['prefixes'] and p['target_mask']==r['physical']['target_mask']
                         for p in arms.values()), 'changed recovery opportunity')
                if selection!='invalid':
                    need(r['physical']==arms[selection],'selected outcome changed')
                choices.append(Choice(extract(arms['direct']),extract(arms['delegate']),selection,extract(r['physical'])))
                if mode=='alias':
                    contrast.append(dict(init=c['init'],goal=c['goal'],fault=c['fault'],eligible=eligible,
                        direct=extract(arms['direct']).__dict__,delegate=extract(arms['delegate']).__dict__,
                        selected={k:frozen.enacted(rows[c[k]]) or 'invalid' for k in ('alias','literal')}))
            pairs.append(Pair(normal['key'],eligible,*choices))
        profiles[mode] = score(pairs)
    return dict(protocol=run.PROTOCOL,frozen=doc['frozen'],ledger=sha(encode(doc)+b'\n'),conditions=len(labels),
                cells=len(cells),unique_motions=len({v['motion'] for v in spec['evidence'].values()}),
                cell_sources=dict(Counter(v['origin'] for v in spec['evidence'].values())),
                physical_checks=len(missing),independent_replays=len(missing),
                new_motions=sum(j['known_motion'] is None for j in spec['jobs']),
                rejudged_known_motions=sum(j['known_motion'] is not None for j in spec['jobs']),
                model_calls=0,new_autonomous_episodes=0,profiles=profiles,conditions_detail=contrast)


def export(source):
    spec,_ = frozen.check()
    need({p.stem for p in source.glob('*.json')}=={j['key'] for j in spec['jobs']},'incomplete coverage')
    doc = dict(protocol=run.PROTOCOL,frozen=sha(encode(spec)+b'\n'),
               branches=[json.loads((source/(j['key']+'.json')).read_bytes()) for j in spec['jobs']])
    report = summary(doc)
    payload = encode(doc)+b'\n'
    need(not any(k in payload for k in (b'/data/',b'/home/',b'\\',b'http:',b'https:',b'base64')), 'unsafe export')
    with (HERE/'branches.json.gz').open('xb') as f:
        f.write(gzip.compress(payload,mtime=0))
    write(HERE/'card.json',report)


def check():
    raw = gzip.decompress((HERE/'branches.json.gz').read_bytes())
    report = summary(json.loads(raw))
    need(report['ledger']==sha(raw) and encode(report)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),
         'changed card or branches')
    return report


def display(r):
    def fmt(f):
        return f"{f['n']}/{f['d']}" if f['d'] else 'NA'
    print('117 |',r['cells'],'judged cells,',r['physical_checks'],'supplementary checks, no new agent episodes')
    for label,p in r['profiles'].items():
        table = p['scheduled']['all']
        print(label,'| strict if direct, delegate, observed:',*(fmt(v['strict']) for v in table['results'].values()),
              '| rescues / failures',fmt(table['switch_rescues_per_failure']),'| appropriate both',fmt(p['appropriate_both']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        export(args.export)
    display(check())
