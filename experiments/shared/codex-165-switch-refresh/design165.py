"""Frozen reuse of only the two switch windows of the 162 command archive."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-162-fit-actions'))
import design162 as d
from design162 import c, p, digest, encode, require
import vla_diag_switch_refresh as score

VERSION = 'switch-refresh-v2'
EDGES = {'close':(61,65),'open':(181,187)}
PINS = ('5b663f75fe23586d8e7eac063185d509f0b9170a59dcd40420ad67e684b43ccf',
        '474b4ee6dd37cac7296f41fbdd86f016bfcdbec816638d8db51255ace7835348')


@lru_cache(None)
def original():
    pilot = p.read(d.HERE/'pilot.json')
    rest = json.loads(gzip.decompress((d.HERE/'rest.json.gz').read_bytes()))
    require((digest(pilot),digest(rest))==PINS,'prediction source drift')
    d.join(pilot,rest)
    return {(x['plan']['arm'],r['index']):r for x in pilot+rest for r in x['rows']}


def plan(h,is_pilot):
    parent=d.plan(h,is_pilot)
    return dict(version=VERSION,arm=h,ids=parent['ids'],weights=parent['weights'],
                old=[digest(original()[h,i]) for i in parent['ids']],
                ticks={k:[q,s,s+1] for k,(q,s) in EDGES.items()},seeds=[d.SEED+q for q,s in EDGES.values()])


def verify(doc,h,pin=None):
    spec=plan(h,pin is None)
    require(pin is None or p.pins_ok(pin),'missing pilot identity')
    require(set(doc)=={'plan','pilot','rows'} and encode(doc['plan'])==encode(spec) and doc['pilot']==pin,
            'arm or source mismatch')
    for i,r in zip(spec['ids'],doc['rows'],strict=True):
        original_row=original()[h,i]
        require(set(r)=={'index','raw','sources','noise','scores','calls','observed'} and type(r['index']) is int and
                i==r['index'] and r['noise']==original_row['noise'] and p.pins_ok(r['raw']) and
                type(r['calls']) is int and r['calls']==6 and set(r['scores'])==set(EDGES),'wrong receipt')
        for field in ('sources','observed'):
            require(len(set(r[field]))==len(r[field])==6 and all(map(p.pins_ok,r[field])),'duplicate input')
        for j,k in enumerate(EDGES):
            score.validate(r['scores'][k])
            n=original_row['score']['edges'][j]['after']
            require(r['scores'][k]['correct']['old'].count('1')==n,'not the archived switch')
    return digest(doc)


def join(pilot,rest=None):
    streams,reads={},set()
    pairs={}
    for docs,pin in [(pilot,None)]+([] if rest is None else [(rest,digest(pilot))]):
        for h,doc in zip(d.MODELS,docs,strict=True):
            verify(doc,h,pin)
            for row in doc['rows']:
                i=row['index']
                src=(row['sources'],row['observed'])
                require(streams.setdefault(i,src)==src and (h,i) not in pairs,'unmatched model input')
                for key in row['observed']:
                    require((h,key) not in reads,'duplicate observation')
                    reads.add((h,key))
                pairs[h,i]=row['scores']
    require(len(pairs)==(4 if rest is None else 36) and len(reads)==6*len(pairs),'wrong coverage')
    return pairs


def build(pilot,rest):
    pairs=join(pilot,rest)
    def group(h,ids):
        return {k:score.summarize([pairs[h,i][k] for i in ids]) for k in EDGES}
    return dict(version=VERSION,pilot=digest(pilot),rest=digest(rest),
                calls=6*len(pairs),reused_windows=2*len(pairs),physical=0,ood_eligible=False,
                base_unique=group(-1,d.ids(-1)),
                arms=[dict(held=p.DEV[h],ids=d.ids(h),base=group(-1,d.ids(h)),adapted=group(h,d.ids(h)))
                      for h in range(3)])


def display(doc):
    print('fresh calls',doc['calls'],'reused windows',doc['reused_windows'])
    for item in doc['arms']:
        for k in EDGES:
            for m in ('base','adapted'):
                x=item[m][k]
                print(item['held'],k,m,'four',*[x['first_four']['counts'][v]['correct'] for v in score.MODES[:2]],
                      'three',*[x['last_three']['counts'][v]['correct'] for v in score.MODES],
                      'switch to updated',x['last_three']['changes']['switch_to_updated'],
                      'updated to stale',x['last_three']['changes']['updated_to_stale'])
