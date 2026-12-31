"""Count unique Atlas situations, grounded instructions and verified panel membership.

A measured request and a screened task are different evidence. No policy, simulator or dispatch.
"""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-408-atlas-cross-panel-census'
VERSION = 'atlas-panel-census-v1'
SOURCES = ('262','307','402')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def raw(value):
    return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')


def pin(obj):
    return sha256(raw(obj)).hexdigest()


def meaning(r):
    atoms = tuple(tuple(x) for x in r['relations'])
    need(len(atoms) in (1,2) and len(atoms)==len(set(atoms)), 'repeated or missing operation')
    need(all(len(t)==3 and t[1]!=t[2] and set(t[1:])<=set(r['items']) for t in atoms),
         'ungrounded goal')
    if r['source']=='402':
        need(all(t[0]=='align_depth' for t in atoms) and len({t[2] for t in atoms})==1 and
             (len(atoms)==2)==(r['axis']=='order'), 'invalid alignment roles')
        return atoms  # The order of pushes changes the instruction, not the end relations.
    need(all(t[0] in ('in','on') for t in atoms) and len({t[1] for t in atoms})==len(atoms) and
         not {t[1] for t in atoms}&{t[2] for t in atoms}, 'inconsistent placement')
    return tuple(sorted(atoms))


def graph(r):
    return r['surface'], tuple(sorted(r['items']))


def start(r):
    return r['physical'],r['seed']


def family(r):
    if r['source']=='402':
        return 'ordered_slide' if len(r['relations'])==2 else 'single_slide'
    if len(r['relations'])==1:
        return 'single_place'
    return 'shared_receiver' if len({x[2] for x in r['relations']})==1 else 'split_place'


def validate(rows):
    """Validate identity aliases before any subset selection; never silently discard bad rows."""
    index = {}
    names = {}
    pairs = defaultdict(list)
    assigned = set()
    for r in rows:
        k,s = r['request'],r['source']
        need(s in SOURCES and type(k) is str and k and k not in index and
             len(set(r['items']))==len(r['items'])==(3 if s=='402' else 5) and type(r['seed']) is int,
             'duplicate request or invalid inventory')
        need(set(r['models'])<={'molmo','tbd','smol'} and r['models']==sorted(set(r['models'])) and
             bool(r['models'])==(s=='262'), 'evidence tier mismatch')
        need(len(r['physical'])==64 and all(ch in '0123456789abcdef' for ch in r['physical']), 'bad layout')
        g,a,m = graph(r),start(r),meaning(r)
        need(names.setdefault(('start',r['start']), (g,a))==(g,a) and
             names.setdefault(('spec',a), (g,r['start']))==(g,r['start']), 'start alias')
        need((a,m) not in assigned,'same task and start counted twice')
        index[k] = r
        assigned.add((a,m))
        if s!='262':
            pairs[s,a].append(r)
    for (s,_), part in pairs.items():
        need(len(part)==2 and sorted(r['side'] for r in part)==[0,1] and
             part[0]['axis']==part[1]['axis'], 'unpaired or inconsistent directions')
        x,y = map(meaning,part)
        axis = part[0]['axis']
        if s=='307':
            need(axis=='sorting' and len(x)==len(y)==2 and all(a[0]==b[0]=='in' and a[1]==b[1]
                 and a[2]!=b[2] for a,b in zip(x,y)) and len({a[2] for a in x+y})==2, 'not a sorting pair')
        elif axis=='order':
            need(x==y[::-1], 'not opposite orders')
        elif axis=='reference':
            need(x[0][1]==y[0][1] and x[0][2]!=y[0][2], 'not opposite references')
        else:
            need(axis=='mover' and x[0][1:]==y[0][1:][::-1], 'not opposite movers')
    need(index, 'empty ledger')
    return index


def subset(rows, ids):
    index = validate(rows)
    need(type(ids) is list and ids and all(type(k) is str and k in index for k in ids) and
         len(set(ids))==len(ids), 'unknown, repeated or empty subset')
    selected = [index[k] for k in ids]
    validate(selected)
    return selected


def sets(rows):
    return dict(surfaces={r['surface'] for r in rows}, inventories={graph(r)[1] for r in rows},
                graphs={graph(r) for r in rows}, layout_specs={r['physical'] for r in rows},
                starts={start(r) for r in rows}, meanings={meaning(r) for r in rows},
                unordered_relations={tuple(sorted(meaning(r))) for r in rows},
                surface_goals={(r['surface'],meaning(r)) for r in rows},
                graph_goals={(graph(r),meaning(r)) for r in rows},requests={r['request'] for r in rows})


def counts(rows):
    return {k:len(v) for k,v in sets(rows).items()}


def census(rows):
    validate(rows)
    groups = {k:[r for r in rows if r['source']==k] for k in SOURCES}
    def split(fn):
        return {k:counts([r for r in rows if fn(r)==k]) for k in sorted(set(map(fn,rows)))}
    def overlap(a,b):
        x,y = sets(a),sets(b)
        return {k:len(x[k]&y[k]) for k in x}
    cross = {i+'_'+j:overlap(groups[i],groups[j]) for i,j in combinations(SOURCES,2)}
    support = defaultdict(set)
    for r in rows:
        support[meaning(r)].add(r['surface'])
    hist = Counter(str(len(x)) for x in support.values())
    return dict(version=VERSION,union=counts(rows),by_source=split(lambda r:r['source']),
                by_surface=split(lambda r:r['surface']),by_family=split(family),overlap=cross,
                support_by_surfaces=dict(hist),placement_union=counts(groups['262']+groups['307']),
                closed_native_panels=counts(groups['262']),
                molmo_tbd_matched=counts([r for r in rows if {'tbd','molmo'}<=set(r['models'])]),
                bidirectional_witness_panels=counts(groups['307']+groups['402']),
                native_scores=None,strict_ood=None,can_issue=False)


def load():
    data = gzip.decompress((HERE/'panels.json.gz').read_bytes())
    book = json.loads(data)
    card = json.loads((HERE/'card.json').read_bytes())
    need(data==raw(book)+b'\n' and pin(book)==card['ledger'] and
         card==dict(ledger=pin(book),sources=book['sources'],**census(book['rows'])), 'catalog drift')
    return book,card


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--subset',type=Path,help='array of verified request IDs, complete pairs for 307 and 402')
    cli.add_argument('--export',type=Path,help='write evaluator-only selected JSON lines to a fresh file')
    args = cli.parse_args()
    book,card = load()
    rows = book['rows']
    if args.subset:
        rows = subset(rows,json.loads(args.subset.read_bytes()))
        card = dict(ledger=card['ledger'],subset=pin(sorted(r['request'] for r in rows)),**census(rows))
    if args.export:
        with args.export.open('xb') as out:
            for r in rows:
                out.write(raw(r)+b'\n')
    print(raw(card).decode('ascii'))
