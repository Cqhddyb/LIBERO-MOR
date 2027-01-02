"""Regrade the same 16 carry requests; terminal, sustained and safety outcomes stay separate."""
import argparse
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import transport493 as bank
from transport493 import base, task, adapter, MODES, HERE, digest, canonical, need, read

PLAN = 'a836df81af3ef08cb88f014a7b9bbd155a447266f5c88ceb131eea42c341cd52'
EVIDENCE = 'ff9678c88ae98c37bfdf0a616649f899f5945af3b415a0e62274f0c2b19b6935'
ORDER = ('native',*MODES)
EVENTS = ('strict','tolerant','nominal20','held20','outside','high_loss','final20')


def events(trace,role,line):
    a = task.score(trace,role,line)
    b = base.second.judge(trace,role,line)
    need(canonical(a) == canonical(b), 'independent interval evaluation disagrees')
    return dict(strict=a['strict'],tolerant=a['tolerant'],nominal20=a['nominal20'],final20=a['final20'],
                held20=a['longest_dwell']>=20,outside=a['outside_ticks']>0,high_loss=a['high_loss_ticks']>0,
                dwell=a['longest_dwell'],forward_um=a['forward_um'],cross_um=a['cross_um'],
                outside_ticks=a['outside_ticks'],high_loss_ticks=a['high_loss_ticks'])


def collect():
    spec,groups,_ = bank.design()
    table = base.parent.ref.read(HERE/'evidence.json.gz')
    need(digest(spec) == PLAN == table['plan'] and set(table) == {'plan','units'} and digest(table) == EVIDENCE,
         'missing or modified transport batch')
    rows = []
    for i,(j,u) in enumerate(zip(spec['jobs'],table['units'],strict=True)):
        bank.check(j,u,groups)
        start,role = j['index'],j['role']
        group = groups[start]
        line = group['screens'][0]['start']['line_um']
        native = group['units'][role]['motion']
        if i%3 == 0:
            rows.append(dict(start=start,role=role,native=events(native['signals'],role,line)))
        row = rows[-1]
        arm = j['proof']['mode']
        need((row['start'],row['role']) == (start,role) and arm == MODES[i%3] and arm not in row,
             'wrong pairing')
        src,trace = native['signals'],u['motion']['signals']
        first = next((t for t,(a,b) in enumerate(zip(src,trace,strict=True),1) if a!=b),None)
        need(first is None or first>j['proof']['first_change'], 'signal leads treatment')
        row[arm] = dict(events(trace,role,line),first_signal_difference=first)
    need(len(rows) == 16 and all(r['native']['strict'] for r in rows), 'missing qualified source')
    return rows


def comparison(rows,event):
    matrix = [[r[k][event] for k in ORDER] for r in rows]
    need(matrix and all(type(t) is bool for row in matrix for t in row), 'incomplete outcome')
    patterns = Counter(''.join(str(int(x)) for x in bits) for bits in matrix)
    def counts(i):
        changes = [int(row[i])-int(row[0]) for row in matrix]
        return dict(count=sum(row[i] for row in matrix), gains=changes.count(1),losses=changes.count(-1))
    flip = lambda r: r[0] == r[1] == r[2] != r[3]
    return dict(arms={k:counts(i) for i,k in enumerate(ORDER)},patterns=dict(sorted(patterns.items())),
                joint_only=sum(flip(row) for row in matrix),
                joint_only_loss=patterns['1110'],joint_only_gain=patterns['0001'],
                interaction_count=sum(int(both)-int(q)-int(m)+int(x) for x,q,m,both in matrix))


def summarize(rows):
    need(len(rows) == len({(r['start'],r['role']) for r in rows}) and rows, 'repeated request')
    result = {e:comparison(rows,e) for e in EVENTS}
    def continuous(k):
        d = {}
        for name in ('forward_um','cross_um','dwell','outside_ticks','high_loss_ticks'):
            values = [r[k][name] for r in rows]
            diff = [r[k][name]-r['native'][name] for r in rows]
            d[name] = dict(span=[min(values),max(values)],paired_span=[min(diff),max(diff)],
                           changed=sum(x != 0 for x in diff))
        return d
    return dict(n=len(rows),order=list(ORDER),events=result,ranges={m:continuous(m) for m in ORDER},
                strict_by_start={str(i):[sum(r[k]['strict'] for r in rows if r['start']==i) for k in ORDER]
                                 for i in sorted({r['start'] for r in rows})})


def example():
    rows = collect()
    result = summarize(rows)
    from audit493 import independent
    independent(rows,result)
    return dict(panel='carry-interface',plan=PLAN,evidence=EVIDENCE,summary=result,rows=rows)


def text_card(doc):
    s = doc['summary']
    lines = ['Carry interface | same fixed skill; no online inference',
             'condition   strict  tolerant  nominal20  dwell>=20  outside  high-loss  forward mm  dwell ticks']
    for k in ORDER:
        counts = ['%d/%d'%(s['events'][e]['arms'][k]['count'],s['n']) for e in EVENTS[:-1]]
        a,b = s['ranges'][k]['forward_um']['span']
        c,d = s['ranges'][k]['dwell']['span']
        lines.append(f'{k:10}  '+('  '.join(f'{t:>6}' for t in counts))+f'    {a/1000:.3f}-{b/1000:.3f}  {c}-{d}')
    lines.append('Only the joint change loses strict success: '+str(s['events']['strict']['joint_only_loss']))
    return '\n'.join(lines)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--expect')
    args = cli.parse_args()
    report = example()
    need(not args.expect or args.expect == digest(report),'changed card')
    print(text_card(report))
    print(digest(report))
