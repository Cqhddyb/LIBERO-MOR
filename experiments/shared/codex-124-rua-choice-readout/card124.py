"""Rebuild an auxiliary white-box choice card and compare it with the frozen free-generation ledgers."""
import argparse
import json
from pathlib import Path

from exam124 import HERE, VERSION, e, encode, native, need, old, panel, sha, verify
from score124 import results

PINS = {'2b':'cc60bd6c99f0848fbbfe1577375acb4aafe583862fa95455ad5d79278da817b2',
        '8b':'8f1486c4ae3b3d203796bc234e0a92e2977e6fad29b4337d31cec6d0002f1466'}


def calculate(docs):
    pilots = json.loads((HERE/'pilots.json').read_bytes())
    need(set(pilots)==set(docs)==set(PINS),'missing or unrelated model')
    scores = {}
    for size,doc in docs.items():
        spec,original = panel(size)
        need(sha(encode(doc)+b'\n')==PINS[size] and verify(spec,size,doc,48)==pilots[size] and
             all(g['button_token_ids']==[32,33] for g in doc['gates'].values()),'changed score or pilot')
        scores[size] = results(spec,original,doc)
    return dict(protocol=VERSION,inputs=e.PANEL,source=native.LEDGERS,readouts=PINS,models=e.PINS,
                new_forwards=96,new_generations=0,new_episodes=0,white_box_only=True,scores=scores)


def check(dirs=None):
    if dirs:
        docs = {size:e.load(path,48) for size,path in zip(PINS,dirs,strict=True)}
        report = calculate(docs)
        for size,doc in docs.items():
            old.write(HERE/(size+'.json'),doc)
        old.write(HERE/'card.json',report)
    docs = {size:native.rebuilt.r.pinned(HERE/(size+'.json'),pin) for size,pin in PINS.items()}
    report = calculate(docs)
    need(encode(report)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),'changed auxiliary card')
    return report


def display(report):
    for size,row in report['scores'].items():
        v = row['restricted']['visual']
        print('124 |',size,'| white-box only',v['single']['n'],'/24',v['actions'],
              '| both images correct',v['same_text_switch_image']['both_correct'],'/12',
              '| paired margin ranks',row['visual_score_order'])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path,nargs=2,metavar=('TWO_B','EIGHT_B'))
    display(check(p.parse_args().export))
