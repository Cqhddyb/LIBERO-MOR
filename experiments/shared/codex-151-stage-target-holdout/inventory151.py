"""Recount recovery and eligibility of D1 inputs. Not a sampler or policy result."""
from __future__ import annotations

from collections import Counter
import gzip
import json

from rebuild151 import HERE,DEV,KEYS,CORPUS,PAIRS,LAYOUTS,corpus,digest,encode,evidence,read,require,verify

PILOT = '56d349adad728bd86de1f7867f8251b6b352e45df4f991ceff2f6f7f841044ef'


def selected(held):
    require(type(held) is int and held in range(3),'unknown held object')
    return [k for k in KEYS if corpus.target_id(k)!=held]


def allocation(held):
    keys = selected(held)
    sources = [s for s in range(3) if held in (s,PAIRS[s])]
    visible = [k for k in keys if k[0] in sources]
    counts = Counter(DEV[corpus.target_id(k)] for k in keys)
    layouts = Counter(k[2] for k in keys)
    require(len(set(keys))==len(keys)==80 and counts=={obj:40 for obj in DEV if obj!=DEV[held]}
            and layouts=={name:40 for name in LAYOUTS},'target or layout imbalance')
    require(len(sources)==2 and len(visible)==len({k[:2] for k in visible})==40,'unmatched bystanders')
    pixels = [evidence()[k][-1] for k in visible]
    require(all(min(p[0])>0 for p in pixels),'one or more images lack a verified bystander')
    return dict(held=DEV[held],sample_keys=digest(keys),training_pool=len(keys),sources=sources,
                by_target=dict(counts),by_layout=dict(layouts),visible_starts=len(visible),
                min_front_pixels=min(min(p[0]) for p in pixels),wrist_both=sum(min(p[1])>0 for p in pixels))


def recount(pilot,rest):
    require(verify(pilot,-1)==PILOT and len(rest)==3,'incomplete input recovery')
    pins = [verify(v,i) for i,v in enumerate(rest)]
    items = [r for v in [pilot,*rest] for r in v['plan']['items']]
    require(tuple(tuple(r['key']) for r in items)==KEYS and len({r['old_record'] for r in items})==120,
            'pilot counted twice or wrong input order')
    for a,b in zip(items[::2],items[1::2],strict=True):
        require(a['first_rgb']==b['first_rgb'] and a['pixels']==b['pixels'],'changed camera across target labels')
    return dict(schema='stage-target-materials-recount-v1',corpus=CORPUS,receipts=[PILOT,*pins],
                frames=120*corpus.HORIZON,source_starts=60,restored=120,files=360,positions_optimized=0,
                policy_trials=0,possible_arms=[allocation(i) for i in range(3)])


def check():
    raw = gzip.decompress((HERE/'recovered.json.gz').read_bytes())
    more = json.loads(raw)
    require(raw==encode(more)+b'\n','noncanonical recovery receipts')
    result = recount(read(HERE/'pilot.json'),more)
    require(encode(result)==encode(read(HERE/'inventory.json')),'unexpected inventory')
    return result


if __name__=='__main__':
    report = check()
    print(digest(report))
    print(json.dumps(report,indent=2))
