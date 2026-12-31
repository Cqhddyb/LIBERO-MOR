"""Independent Python stdlib recount from the fixed manifest and compact event columns.

No imports from the primary reader, organizer enrollment tools or simulator.
This rechecks event joins and tables, not the archived training run or CPU replay.
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

SHARED = Path(__file__).resolve().parents[1]
PRIMARY = 'held_out_as_stage_target'
CONTROL = 'neither_supervised'
NAMES = {1:('bbq_sauce','chocolate_pudding'),3:('chocolate_pudding','bbq_sauce'),
         4:('cream_cheese','alphabet_soup'),5:('ketchup','bbq_sauce'),6:('milk','cream_cheese')}
PROBES = [('s0','C2_rebind'),('C1_spatial','C1C2_swapped_B')]


def check(condition):
    if not condition:
        raise ValueError('different independent count or input')


def load(path,expected):
    raw = (SHARED/path).read_bytes().replace(b'\r\n',b'\n')
    check(sha256(raw).hexdigest()==expected)
    return json.loads(raw)


def tab(rows,project):
    a,b,c,d = [sum(project(r)==bits for r in rows) for bits in product((False,True),repeat=2)]
    check(a+b+c+d==len(rows))
    return dict(n=len(rows),left=c+d,right=b+d,both=d,left_only=c,right_only=b,neither=a,
                right_given_left=d/(c+d) if c+d else None)


def recount():
    eps = load('vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
               '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')['episodes']
    runs = load('codex-030-benchmark-execution/policy_changes.json',
                '78bdfb9f2e45a4d3af8a6a3f3acc982999baa05c543f14edd7a8b1e13c72f5ab')['policies']
    slots = {(e['suite_task_index'],e['init_index'],e['probe']):j for j,e in enumerate(eps)
             if e['suite']=='libero_object' and e['probe'] in sum(PROBES,())}
    check(len(slots)==100)
    tables = {}
    before = None
    for arm in ('zero','A0D0','A0D1'):
        data = runs[arm]['base']
        raw = {row[0]:row for row in data['rows']}
        check(sorted(raw)==list(range(560)) and len(data['rows'])==560)
        groups = {PRIMARY:[],CONTROL:[]}
        for source,slot,i in product(NAMES,range(5),range(2)):
            key = PRIMARY if source!=6 else CONTROL
            rec = []
            for probe,name in zip(PROBES[i],NAMES[source],strict=True):
                j = slots[source,slot,probe]
                row = raw[j]
                check(eps[j]['primary_targets']==[name+'_1'] and row[1] is (row[8] and not row[9]))
                first = row[11] in ('A','B','target') and row[12]==name+'_1' and row[13] is not None
                rec.append((name,first,row[1]))
            # A is the untrained one in sources 3,4,5. Leave source 6 alone.
            if source in (3,4,5):
                rec.reverse()
            groups[key].append((source,slot,i,*rec))
        counts,changes = {},{}
        for key,rows in groups.items():
            metrics = {'strict':2,'requested_first':1}
            def pair(g):
                return {name:tab(g,lambda r:(r[3][k],r[4][k])) for name,k in metrics.items()}
            def split(pos,labels):
                return {label:pair([r for r in rows if r[pos]==idx]) for idx,label in labels}
            names = {v[0] for r in rows for v in r[3:]}
            counts[key] = dict(pairs=pair(rows),by_source=split(0,[(s,str(s)) for s in {r[0] for r in rows}]),
                by_layout=split(2,enumerate(('original','swapped'))),
                first_then_strict={name:tab(rows,lambda r:r[j][1:]) for j,name in ((3,'control'),(4,'candidate'))},
                by_target_first_then_strict={n:tab([v for r in rows for v in r[3:] if v[0]==n],lambda v:v[1:])
                                             for n in names},
                all_four=dict(starts=len(rows)//2,**{name:sum(all(v[k] for r in rows[t:t+2] for v in r[3:])
                    for t in range(0,len(rows),2)) for name,k in metrics.items()}))
            if before:
                matched = list(zip(before[key],rows,strict=True))
                changes[key] = {side:{m:tab(matched,lambda r:(r[0][j][k],r[1][j][k])) for m,k in metrics.items()}
                                for j,side in ((3,'control'),(4,'candidate'))}
        if arm=='zero':
            before = groups
        tables[arm] = counts,changes
    return tables


if __name__=='__main__':
    tables = recount()
    card = json.loads(Path(__file__).with_name('transfer.json').read_bytes())
    check(tables.pop('zero')==(card['zero']['same_requests'],{}))
    check(set(tables)==set(card['updates']))
    for k,(a,b) in tables.items():
        check(a==card['updates'][k]['results'] and b==card['updates'][k]['from_zero'])
    print('300 observations; both event tables, partitions and pre/post transitions agree')
