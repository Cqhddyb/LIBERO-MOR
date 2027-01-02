"""Recount clocks from raw grant ends and worker durations, without importing the cost panel."""
from collections import Counter
import gzip
from math import ceil
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
from vla_diag_pair_host import digest, read, canonical, need

ANCHOR = 'dc43b574e4fc6e9105ea80a51563f8ac9eae46cebb8938697c2fd43de23c4b88'


def evidence(folder,name,seal):
    import json
    doc = json.loads(gzip.decompress((folder/(name+'.json.gz')).read_bytes()))
    need(digest(doc)==seal,'changed input')
    return doc['units']


def counts(lane):
    total = Counter()
    waits = {k:[] for k in ('all','upper','skill','after_return','to_direct','redelegate')}
    for u in lane:
        tr,rec = u['trace'],u['record']
        cam = tr['camera']
        blocks = {b['at']:b for b in tr['blocks']}
        t = dict(wall_ns=rec['wall_ns'],wait_ns=rec['wait_ns'],sim_ns=rec['sim_us']*1000,
                 replay_ns=tr['replay_ns'],reads=cam['requests'],captures=cam['captures'],hits=cam['hits'],
                 camera_ns=cam['ns'],blocks=len(blocks),returned=len(tr['grants']),delegated=0,
                 upper_ns=0,skill_ns=0,switch_to_direct=0,actionable=0)
        t['other_ns'] = t['wall_ns']-t['wait_ns']-t['camera_ns']
        t['wall_minus_sim_ns'] = t['wall_ns']-t['sim_ns']
        for b in blocks.values():
            waits['upper'].append(b['upper_ns'])
            waits['all'].append(b['upper_ns']+b['skill_ns'])
            t['upper_ns'] += b['upper_ns']
            if b['skill_ns']:
                t['skill_ns'] += b['skill_ns']
                t['delegated'] += 1
                waits['skill'].append(b['skill_ns'])
        for g in tr['grants']:
            need(g['returned'] and g['limit']==g['end'] and g['remaining']==280-g['end'],'grant changed')
            if g['remaining']:
                b = blocks[g['end']]
                elapsed = b['upper_ns']+b['skill_ns']
                waits['after_return'].append(elapsed)
                waits['to_direct' if not b['skill_ns'] else 'redelegate'].append(elapsed)
                t['actionable'] += 1
                t['switch_to_direct'] += not b['skill_ns']
        need(t['wait_ns']==t['upper_ns']+t['skill_ns'] and t['other_ns']>0,'clock disagreement')
        total.update(t)
    def timing(seq):
        def pick(p):
            return sorted(seq)[ceil(p*len(seq)/100)-1] if seq else None
        return dict(n=len(seq),p50_ns=pick(50),p95_ns=pick(95),sum_ns=sum(seq),
                    over_50ms=len([x for x in seq if x>50000000]))
    return dict(total=dict(total),calls={k:timing(s) for k,s in waits.items()})


def order(d):
    x,y = d['wall_ns'],d['wait_ns']
    return 'tie' if not x or not y else 'same' if (x>0)==(y>0) else 'opposite'


def panel(rows):
    left,right = [counts([x[j] for x in rows]) for j in (0,1)]
    diffs = []
    for a,b,line in rows:
        s,t = [counts([x])['total'] for x in (a,b)]
        d = {k:t[k]-s[k] for k in s}
        need(line['left']==s and line['right']==t and line['delta']==d and line['direction']==order(d), 'pair')
        diffs.append(d)
    delta = {k:sum(x[k] for x in diffs) for k in diffs[0]}
    directions = [order(d) for d in diffs]
    return dict(n=len(rows),left=left,right=right,delta=delta,direction=order(delta),
                per_pair={k:directions.count(k) for k in ('same','opposite','tie')},
                right_shorter_wall_longer_wait=sum(order(d)=='opposite' and d['wait_ns']>0 for d in diffs),
                right_longer_wall_shorter_wait=sum(order(d)=='opposite' and d['wait_ns']<0 for d in diffs))


def audit(card):
    root = HERE.parent/'codex-478-rua-crossed-carry'
    rows = []
    for phase in ('pilot','rest'):
        sub = card['carry']['phases'][phase]
        data = [evidence(root,phase+'.'+k,seal) for k,seal in zip(('direct','hybrid'),sub['seals'],strict=True)]
        part = list(zip(*data,sub['rows'],strict=True))
        need(len(part)==8 and all(e['same_path'] for _,_,e in part) and
             canonical(panel(part))==canonical(sub['same_path'])==canonical(sub['all_pairs']), 'phase')
        rows += part
    need(canonical(panel(rows))==canonical(card['carry']['pooled_phases']),'combined')
    lift = card['changed_lift']
    data = [evidence(HERE.parent/'codex-441-rua-grip-fallback',k,s)
            for k,s in zip(('keep','open'),lift['seals'],strict=True)]
    need(lift['same_path'] is None and canonical(panel(list(zip(*data,lift['rows'],strict=True))))==
         canonical(lift['all_pairs']), 'changed lift')
    need(card['pace_success'] is None and digest(card)==ANCHOR,'wrong projection')


if __name__=='__main__':
    audit(read(HERE/'card.json'))
    print('All timing fields agree:', ANCHOR)
