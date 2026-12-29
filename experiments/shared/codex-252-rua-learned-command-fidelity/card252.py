"""Complete transport controls only. A score requires agreement with the standalone reader."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit252 import (CONTROL, HERE, PILOT, PLAN, SOURCES, TAPES, accepted, digest, need, quality, read)

SHARDS = (
    'd1461c621786408866cb592a7b03ac4315605ac716bd3d821e20e0775cc54376',
    '8083cdefabc7d04e480950566d303ddbf6ddd59cbeb485e59a45fb769751808a',
    '5847b31a2153b2e9ed0f154d6b639fa9c7e2b7545f85db191d65a38bc4ac718d',
    '7de76a2ec808c1e99276e5ad449cdf0698901991e4ad87b7bb7dd1c480ce5af6',
    '00c462b2f20f3d3af88bcdf10ae19a7ecd3cca5b17bb1242d2f8610a31d5c427',
    '6bc2f0b641df7565fe1fc3e38aee4c8944fe0c77e89117e983ac486dd059da9f',
)
BINDING = 'b8dee5a322d63b94837589292520195dc8d1c6183fbe140094807b42515ecb98'


def calculate():
    need(digest([CONTROL,PILOT,*SHARDS])==BINDING,'unregistered publication')
    triples = accepted(HERE,SHARDS)
    need(set(triples)==set(range(126)),'missing source trajectory')
    plan = read(HERE/'plan.json')
    grouped = {name:[] for name in SOURCES}
    for n,g in enumerate(plan['groups']):
        for side,r in enumerate(g['rows']):
            group = triples[2*n+side]
            need(group['f32']['ticket']['slot']==r['slot'] and group['f32']['ticket']['parent']==r['parent'],
                 'wrong physical reference')
            grouped[r['source']].append(group)
    need(all(len(v)==63 for v in grouped.values()),'imbalanced controls')
    return dict(schema='rua-fixed-transport-results-v1',plan=PLAN,tapes=TAPES,receipts=BINDING,
                original_starts=68,full_score=None,excluded_pairs=5,paired_starts=63,policy_calls=0,
                historical_controls=126,quantized=252,control_hz=20,ticks=280,unchanged=120,
                by_source={k:quality.panel(v) for k,v in grouped.items()})


def verified():
    card = calculate()
    check = subprocess.check_output([sys.executable,'-B','-I','-S',str(HERE/'independent252.py'),'--json'])
    need(digest(card)==digest(json.loads(check)),'independent result differs')
    return card


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true',help='create a NEW card only after both readers agree')
    result = verified()
    path = HERE/'card.json'
    if parser.parse_args().write:
        with path.open('xb') as stream:
            stream.write(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n')
    need(digest(read(path))==digest(result),'published card mismatch')
    print('paired starts:',result['paired_starts'],'controls:',result['historical_controls'],
          'quantized:',result['quantized'],'card:',digest(result))
