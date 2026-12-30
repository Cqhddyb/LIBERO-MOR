"""Paired object-cluster sensitivity for the two registered transfer endpoints only."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score332 as card
from score332 import b, pin, need

SEED = 33220261231
DRAWS = 10_000
NAMES = ('small','large','difference')


def summarize(counts):
    n = sum(c['n'] for c in counts)
    x = sum(c['small'] for c in counts)
    y = sum(c['large'] for c in counts)
    need(0<=x<=n and 0<=y<=n,'invalid counts')
    return dict(n=n,small=x,large=y,difference=y-x,
                rates={k:v/n if n else None for k,v in zip(NAMES,(x,y,y-x),strict=True)})


def strata(observations):
    # Same physical opportunity denominator for the two participants.
    objects = defaultdict(list)
    surfaces = defaultdict(list)
    for pair,surface,x,y in observations:
        need(type(x) is bool and type(y) is bool,'unobserved or non-binary pair')
        objects[pair].append((x,y))
        surfaces[surface].append((x,y))
    def tally(group):
        return {k:card.pairs.transition(v) for k,v in sorted(group.items())}
    return tally(objects),tally(surfaces)


def nearest(seq):
    if not seq:
        return None
    x = sorted(seq)
    return [x[(len(x)*p-1)//40] for p in (1,39)]


def bootstrap(labels,by_metric):
    need(len(set(labels))==len(labels)==44 and labels==sorted(labels),'unregistered cluster order')
    vectors = {}
    samples = {}
    for metric,counts in by_metric.items():
        need(set(counts)<=set(labels),'unknown object cluster')
        vectors[metric] = [tuple(counts.get(k,{}).get(name,0) for name in ('n','small','large')) for k in labels]
        samples[metric] = {k:[] for k in NAMES}
    rng = random.Random(SEED)
    for _ in range(DRAWS):
        indices = [rng.randrange(44) for _ in range(44)]
        for metric,vec in vectors.items():
            n = small = large = 0
            for i in indices:
                total,x,y = vec[i]
                n += total
                small += x
                large += y
            if n:
                for k,t in zip(NAMES,(small,large,large-small),strict=True):
                    samples[metric][k].append(t/n)
    out = {}
    for metric,items in samples.items():
        valid = len(items['small'])
        nonempty = sum(v[0]>0 for v in vectors[metric])
        out[metric] = dict(contributing_clusters=nonempty,valid=valid,empty=DRAWS-valid,
                           percentile95={k:nearest(v) if nonempty>=5 else None for k,v in items.items()})
    return out


def sensitivity(x,y,groups,comparison):
    where = {}
    for q,t,_ in b.inputs():
        _,surface,a,c = t['scene'].split('--')
        where[q['slot'],q['goal'],q['initial']] = (a+'--'+c,surface)
    need(set(x)==set(y)==set(where) and len(where)==640,'incomplete session set')
    labels = sorted({obj for obj,surface in where.values()})
    surfaces = sorted({surface for obj,surface in where.values()})
    values = dict(strict=[(*where[k],x[k]['strict'],y[k]['strict']) for k in where],required=[])
    for pair in groups['fixed_goal']['strict']:
        left,right = pair
        need(left[:2]==right[:2] and left[2]!=right[2] and where[left]==where[right],'cross-cluster pair')
        values['required'].append((*where[left],*[card.both(f,pair,'correct_strict') for f in (x,y)]))
    refs = dict(strict=comparison['changes']['strict'],
                required=comparison['required_both_commands_and_completed']['fixed_goal']['strict'])
    need(len(values['required'])==57 and len(surfaces)==4,'changed eligibility or surface count')
    out = {}
    for metric,records in values.items():
        clusters,tables = strata(records)
        # Preserve clusters with no eligible switch instead of drawing only from the eligible subset.
        for obj in labels:
            clusters.setdefault(obj,card.pairs.transition([]))
        for surface in surfaces:
            tables.setdefault(surface,card.pairs.transition([]))
        direct = card.pairs.transition((u,v) for _,_,u,v in records)
        need(direct==refs[metric] and summarize(list(clusters.values()))==summarize(list(tables.values()))
             ==summarize([direct]),'different published or stratified counts')
        omitted = {s:summarize([tables[k] for k in surfaces if k!=s]) for s in surfaces}
        out[metric] = dict(full=summarize([direct]),objects=clusters,tables=tables,omit=omitted)
    intervals = bootstrap(labels,{k:v['objects'] for k,v in out.items()})
    return dict(schema='transfer-object-clusters-v1',pair=pin(comparison),clusters=len(labels),
                seed=SEED,draws=DRAWS,unit='proportion',counts=out,bootstrap=intervals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    for side in ('small','large'):
        parser.add_argument('--'+side+'-index',type=Path,required=True)
        parser.add_argument('--'+side+'-seal',required=True)
    parser.add_argument('--verify',type=Path)
    args = parser.parse_args()
    card.check332.verify()
    tab = b.r.reference.card.grid(card.receive.reference())
    groups = card.required(tab)
    def read(path,seal):
        index = json.loads(path.read_bytes(),object_pairs_hook=b.wire.strict_object)
        return card.participant(args.folder,index,seal,tab,groups)
    one = read(args.small_index,args.small_seal)
    two = read(args.large_index,args.large_seal)
    result = sensitivity(one[1],two[1],groups,card.comparison(one,two,groups))
    if args.verify:
        card.large.public.verify(result,args.verify)
    print(b.wire.encode(result).decode())


if __name__=='__main__':
    main()
