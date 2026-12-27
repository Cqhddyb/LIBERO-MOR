"""Paired descriptive calibration for two complete six-request panels, not a model leaderboard."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from vla_diag_atlas_components import LAYERS, MEASURES, bank, need, score, summarize


def sites(plan):
    return {(s['scene'],s['init']):bank.canonical({k:s[k] for k in ('trace','handover','rgb')})
            for s in plan['starts']}


def distribution(pairs):
    """Rows are the first policy, columns the second. Keep empty cells explicit."""
    def cross(key,dimension):
        counts = [[0]*dimension for _ in range(dimension)]
        for a,b in pairs:
            counts[key(a)][key(b)] += 1
        return counts

    table = {}
    for k in MEASURES:
        table[k] = dict(independent_pass_count=cross(lambda r:sum(r['singles'][k]),3),
                        both_independent_pass=cross(lambda r:all(r['singles'][k]),2),
                        joint_pass=cross(lambda r:r['joint'][k],2))
    return dict(sentences=len(pairs),starts=len({(x['scene'],x['init']) for x,_ in pairs}),
                first=summarize([x for x,_ in pairs]),second=summarize([y for _,y in pairs]),paired=table)


def compare(first,second):
    """Each argument is (plan, independently registered canonical digest, results)."""
    a,b = first[0],second[0]
    reports = [score(*side) for side in (first,second)]
    need(a['identity']['policy']!=b['identity']['policy'] and
         a['identity']['reset_seed']==b['identity']['reset_seed'],'expected distinct policies with the same seed')
    need(sites(a)==sites(b),'different starts, handovers or cameras')
    out = dict(schema='atlas-paired-components-v1',plans=[r['plan_sha256'] for r in reports],
               complete=all(r['complete'] for r in reports),missing=[r['missing'] for r in reports],scores=None)
    if not out['complete']:
        return out

    def index(report):
        rows = report['scores']['sentences']
        result = {(x['scene'],x['init'],x['goal']):x for x in rows}
        need(len(result)==len(rows)==2*len(a['starts']),'duplicate or missing sentence')
        return result

    left,right = map(index,reports)
    need(left.keys()==right.keys(),'unpaired assignments')
    layers = Counter()
    pairs = []
    for k in sorted(left):
        x,y = left[k],right[k]
        layers[x['layer'],y['layer']] += 1
        # Profiles must agree WITHIN each triple. Different policies need not share a response.
        if x['layer']==y['layer']=='matched':
            pairs.append((x,y))
    rooms = sorted({x['workspace'] for x in left.values()})
    out['scores'] = dict(registered=len(left),layer_order=list(LAYERS),
                         layer_counts=[[layers[i,j] for j in LAYERS] for i in LAYERS],
                         common=distribution(pairs),
                         by_workspace={w:distribution([(x,y) for x,y in pairs if x['workspace']==w]) for w in rooms})
    return out


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('first','second'):
        parser.add_argument('--'+name,nargs=3,metavar=('PLAN','PIN','RESULTS'),required=True)
    args = parser.parse_args()
    def side(plan,pin,rows):
        return json.loads(Path(plan).read_bytes()),pin,json.loads(Path(rows).read_bytes())
    card = compare(side(*args.first),side(*args.second))
    print(json.dumps(card,sort_keys=True,indent=2,allow_nan=False))
    if not card['complete']:
        raise SystemExit(2)
