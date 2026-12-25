"""AT09m: render only the two practice-layout controls absent from AT09j."""
import argparse
import json
import os
from pathlib import Path

import experience_bank as bank
from bank_audit import HERE, encode, need, sha
from native_reset import configure, save

EXAM_PIN = 'f6607b54cc7008b134aaa9a20d353503f8d9ab50ce4bbd15aae35f099a397120'
PROTOCOL = 'AT09m-rua-practice-views-v1'


def lock():
    raw=(HERE/'experience_bank.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==EXAM_PIN,'exam source drift')
    exam=bank.report(json.loads(raw)['rows'])
    need(encode(exam)+b'\n'==raw,'bad exam receipt')
    controls=bank.controls()
    practice=[controls[bank.DEMO,g] for g in bank.ROUTES]
    need(bank.DEMO not in bank.EXAM and not {c['key'] for c in practice}&{r['control'] for r in exam['rows']},
         'practice-control overlap')
    return practice,exam['rows']


def report(rows):
    _,exam=lock()
    bank.verify_views(rows,(bank.DEMO,))
    def pairs(items):return {tuple(r[k]) for r in items for k in ('before','after')}
    need(not pairs(rows)&pairs(exam) and len(pairs(rows))==3,'overlapping observation pairs')
    return dict(protocol=PROTOCOL,exam_pin=EXAM_PIN,source=bank.PIN,layout=bank.DEMO,rows=rows,
                summary=dict(controls_replayed=2,shared_pick_views=1,terminal_view_pairs=2,
                             policy_calls=0,new_physical_trials=0))


def run(root,source):
    controls,_=lock()
    root.mkdir(parents=True)
    need(os.environ['CUDA_VISIBLE_DEVICES']=='' and configure(root)==bank.prior()['stack'],'CPU only')
    bank.sensor.software_device()
    save(root/'lock.json',dict(protocol=PROTOCOL,exam=EXAM_PIN,inputs=[c['key'] for c in controls]))
    rows=[bank.render(root,source,c) for c in controls]
    doc=report(rows)
    save(root/'practice_views.json',doc)
    print(doc['summary'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--run',type=Path)
    parser.add_argument('--source',type=Path)
    args=parser.parse_args()
    if args.verify:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=report(json.loads(raw)['rows'])
        need(encode(doc)+b'\n'==raw,'altered practice views')
        print(sha(raw),doc['summary'])
    else:run(args.run.resolve(),args.source.resolve(strict=True))
