"""What did end-of-block sampling miss? Evaluator-only, never changes a command or score."""
from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_retention as paired
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_rua_retention as paired

require = paired.require
CUT, END, WIDTH = paired.CUT, paired.END, paired.WINDOW
SIGNALS = ('invalid','predicate_missing','receiver_contact_missing','finger_contact')
SPACING = (1,2,5,10)


def flags(code):
    require(type(code) is str and len(code)==1 and code in '01234567','need an observed three-bit local event')
    bits = int(code)
    return code!='3', not bits&1, not bits&2, bool(bits&4)


class Block:
    """Push one confirmed physical tick at a time. Offsets are one-based, scoped to this block."""
    def __init__(self):
        self.n = 0
        self.signals = {k:dict(count=0,first=None,last=None) for k in SIGNALS}

    def push(self, code):
        require(self.n<WIDTH,'full block')
        values = flags(code)
        self.n += 1
        for dst,val in zip(self.signals.values(),values,strict=True):
            dst['last'] = val
            if val:
                dst['count'] += 1
                if dst['first'] is None:
                    dst['first'] = self.n

    def finish(self):
        require(self.n==WIDTH,'partial block; no imputation')
        return {k:dict(v) for k,v in self.signals.items()}


def signal_trace(events, summaries):
    """A run may span several blocks. Do not reset run history on a return."""
    high = [i for i,v in enumerate(events,1) if v]
    runs = []
    for t in high:
        if not runs or t>runs[-1][1]+1:
            runs.append([t,t])
        else:
            runs[-1][1] = t
    affected = [i for i,r in enumerate(summaries) if r['count']]
    hidden = [i for i in affected if not summaries[i]['last']]
    first = min((i*WIDTH+summaries[i]['first'] for i in affected),default=None)
    require(sum(r['count'] for r in summaries)==len(high) and first==min(high,default=None) and
            [r['last'] for r in summaries]==events[WIDTH-1::WIDTH] and
            affected==sorted(set((i-1)//WIDTH for i in high)), 'lossy event summary')
    alarms = {}
    for spacing in SPACING:
        seen = [i for i in high if not i%spacing]
        hits = []
        for a,b in runs:
            hit = a + (-a)%spacing
            if hit<=b:
                hits.append(hit-a)
        alarms[str(spacing)] = dict(first=seen[0]+CUT if seen else None, missed=len(runs)-len(hits),
                                    sampled_runs=len(hits),delays=hits)
    return dict(first=CUT+first if first else None,ticks=len(high),runs=len(runs),
                affected_blocks=len(affected),end_positive=len(affected)-len(hidden),hidden=len(hidden),
                both_ends_clear=sum(i==0 or not summaries[i-1]['last'] for i in hidden),
                terminal_hidden=len(summaries)-1 in hidden,
                sampled=alarms)


def trace(first):
    require(type(first) is str and len(first)==END and set(first)<=set('01234567'),'need all 560 physical events')
    if first[CUT-WIDTH:CUT]!='3'*WIDTH:
        return None
    blocks = []
    for offset in range(CUT,END,WIDTH):
        block = Block()
        for ch in first[offset:offset+WIDTH]:
            block.push(ch)
        blocks.append(block.finish())
    cols = zip(*(flags(k) for k in first[CUT:]))
    return {k:signal_trace(list(events),[b[k] for b in blocks]) for k,events in zip(SIGNALS,cols,strict=True)}


def summarize(items):
    eligible = [item for item in items if item is not None]
    out = dict(paths=len(items),eligible=len(eligible),blocks=len(eligible)*((END-CUT)//WIDTH))
    for name in SIGNALS:
        vals = [v[name] for v in eligible]
        if not vals:
            out[name] = None
            continue
        s = {k:sum(v[k] for v in vals) for k in ('ticks','runs','affected_blocks','end_positive',
                                                  'hidden','both_ends_clear','terminal_hidden')}
        s.update(affected_paths=sum(bool(v['ticks']) for v in vals),
                 paths_with_hidden=sum(bool(v['hidden']) for v in vals),
                 paths_with_clear_ends=sum(bool(v['both_ends_clear']) for v in vals),sampled={})
        for h in map(str, SPACING):
            sample = [v['sampled'][h] for v in vals]
            delays = Counter(str(t) for r in sample for t in r['delays'])
            onsets = Counter(str(a['first']-v['first']) for v,a in zip(vals,sample) if a['first'] is not None)
            s['sampled'][h] = dict(seen_runs=sum(r['sampled_runs'] for r in sample),
                missed_runs=sum(r['missed'] for r in sample),paths_with_missed_runs=sum(r['missed']>0 for r in sample),
                paths_never_seen=s['affected_paths']-sum(onsets.values()),
                delay_in_seen_runs=dict(delays),first_seen_lag_by_path=dict(onsets))
        out[name] = s
    return out


def score(plan,pin,records):
    """One authenticated 195-format pair per instruction, in either submitted order."""
    base = paired.score(plan,pin,records)
    source = {r['arm']:r for r in records}
    by = {order:[] for order in paired.ORDERS}
    for case in plan['cases']:
        for j,order in enumerate(paired.ORDERS):
            row = source[case[order]]
            by[order].append(trace(row['events'][case['targets'][j]]))
    by['all'] = by['sentence'] + by['reverse']
    counts = {k:summarize(v) for k,v in by.items()}
    require(all(c['eligible']==base['by_order'][k]['at_return'] for k,c in counts.items()),'eligibility mismatch')
    return dict(schema='rua-return-sampling-v1',plan=pin,submitted=base['submitted'],
                cases=base['cases'],starts=base['starts'],by_order=counts,
                note='Event audit only. Ten-tick boundaries are a sampling grid, not proof of actual grants.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--pin',required=True)
    a = parser.parse_args()
    result = score(paired.read(a.folder/'plan.json'),a.pin,paired.read(a.folder/'returns.json'))
    print(paired.encode(result).decode())
