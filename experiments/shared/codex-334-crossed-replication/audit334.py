"""Independent rectangular counts from the compact ledgers. No imports from the scorer."""
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(x):
    if not x:
        raise ValueError('independent recount mismatch')


def read(path):
    b = path.read_bytes()
    v = gzip.decompress(b) if path.suffix=='.gz' else b.replace(b'\r\n',b'\n')
    data = json.loads(v)
    check(v==json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n')
    return data,sha256(v[:-1]).hexdigest()


def verify(plan,ledger,summary):
    # The second implementation lists all row pairs, rather than grouping first.
    rows = plan['rows']
    pairs = [(u,v) for u,x in enumerate(rows) for v,y in enumerate(rows) if
             x['surface'] < y['surface'] and x['objects']==y['objects'] and x['task']==y['task']]
    reuse = Counter(k for pair in pairs for k in pair)
    d = summary['design']
    check(d['rectangles']==len(pairs) and d['positions']==2*len(rows) and
          d['paired_positions']==2*len(reuse) and d['max_reuse']==max(reuse.values(),default=0) and
          d['positions_by_reuse']==Counter(str(reuse[i]) for i in range(len(rows)) for _ in (1,2)))
    for measure,m in summary['metrics'].items():
        sets,means = [],[]
        for name in plan['peers']:
            tab = m['by_peer'][name]
            records = ledger['peers'][name]
            ok = {x for x,a in records.items() if a[measure]}
            check(tab['original']['yes']==len(ok) and tab['complete_rows']['yes']==sum(set(r['ids'])<=ok for r in rows))
            cells = {pair:''.join(str(int(k in ok)) for i in pair for k in rows[i]['ids']) for pair in pairs}
            histogram = Counter(cells.values())
            check(histogram==Counter(tab['patterns']))
            bins = Counter()
            passed = set()
            clusters = defaultdict(list)
            for (u,v),word in cells.items():
                n = word.count('1')
                if n==4:
                    passed.add((u,v))
                if n==2:
                    gap = word.rfind('1')-word.find('1')
                    key = ('one_surface' if word in ('1100','0011') else 'one_direction' if gap==2 else 'diagonal')
                else:
                    key = ['none','one',None,'three','four'][n]
                bins[key] += 1
                clusters[tuple(rows[u]['objects'])].append(n==4)
            check(bins==Counter(tab['shapes']) and tab['any']['yes']==len(pairs)-bins['none'] and
                  tab['all_four']['yes']==len(passed) and
                  tab['both_directions']['yes']==bins['one_surface']+bins['three']+2*bins['four'] and
                  tab['same_direction_across_surfaces']['yes']==bins['one_direction']+bins['three']+2*bins['four'])
            sets.append(passed)
            means.append(sum(Fraction(sum(xs),len(xs)) for xs in clusters.values())/len(clusters) if clusters else None)
            if ledger['required'] is not None:
                need = {i:x[measure] for i,x in enumerate(ledger['required']) if x[measure] is not None}
                keep = [(u,v) for u,v in pairs if u in need and v in need]
                out = m['switch']
                check(out['required_on_both']==len(keep) and out['required_rows']==len(need))
                acts, routes = set(),set()
                for pair in keep:
                    if all(records[k]['retry'] is (j!=need[i]) for i in pair for j,k in enumerate(rows[i]['ids'])):
                        acts.add(pair)
                    if all(records[k]['route_ok'] for i in pair for k in rows[i]['ids']):
                        routes.add(pair)
                subset = {'choices':acts,'routes':routes,'both':passed.intersection(keep),'all':acts & routes & passed}
                for key,part in subset.items():
                    check(out['peers'][name][key]['yes']==len(part) and out['peers'][name][key]['n']==len(keep))
        a,b = sets
        check(m['matched']==dict(both=len(a&b),left_only=len(a-b),right_only=len(b-a),
                                 neither=len(pairs)-len(a|b),n=len(pairs)))
        x,y = means
        check(m['equal_object_pair']['mean']==(dict(left=float(x),right=float(y),right_minus_left=float(y-x))
                                              if x is not None else None))


if __name__=='__main__':
    for label in ('native','rua'):
        p,a = read(HERE/(label+'-plan.json.gz'))
        e,b = read(HERE/(label+'-events.json.gz'))
        r,h = read(HERE/(label+'-card.json'))
        check(a==e['plan']==r['plan'] and b==r['ledger'])
        verify(p,e,r)
        print(label,a,b,h)
