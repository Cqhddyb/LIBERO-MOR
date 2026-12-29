"""Third, separately reported panel. Never select only successful controls."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PARENT = 'codex-270-atlas-destination-square'
CARD = '1a7f56a702f1994aaba843c6efbba6ea4cc0d77b5597707a8521a6e94fcb6f75'
sys.path[:0] = [str(HERE),str(HERE.parent/PARENT)]
import independent270 as parent
import independent271 as audit
import card271 as main
from card271 import api, digest, read, require, write


def grouped(jobs,rows):
    require(len(jobs)==len(rows)==350, 'need every shared-bin trial')
    buckets = {'ap-bp':[], 'ar-br':[]}
    for i,(j,r) in enumerate(zip(jobs,rows,strict=True)):
        require(r['ticket']==dict(roster=parent.PLAN,index=i,key=j['key']) and
                j['goal']==('ap-bp','ar-br')[i%2], 'unmatched control')
        buckets[j['goal']].append(main.to_columns(j,r))
    result = {}
    for key,pairs in buckets.items():
        report = api.summarize(api.trace(*pair) for pair in pairs)
        require(digest(report)==audit.pin(audit.recount(pairs)), 'destination recount mismatch')
        result[key] = report
    return result


def build():
    card = parent.load(parent.HERE/'card.json',CARD)
    core = parent.recount(True)
    require(digest(core)==digest(card['core']), 'parent verdict mismatch')
    jobs,rows,_,_ = parent.inputs(True)
    panel = main.geometry(jobs,rows,core['receipts'])
    other = audit.geometry(PARENT,core['plan'],core['receipts'])
    require(digest(panel['result'])==audit.pin(other), 'shared-bin recount mismatch')
    require(panel['starts']==175 and panel['requests']==350, 'changed population')
    return dict(schema=api.SCHEMA,first_panels=audit.FIRST,parent=CARD,shared=panel,
                by_destination=grouped(jobs,rows),pooled=None,strict_score=None,
                new_motion_trials=0,new_model_calls=0)


def check():
    doc = build()
    require(digest(doc)==digest(read(HERE/'shared.json')), 'shared-bin result mismatch')
    return doc


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    if args.write:
        write(HERE/'shared.json',build())
    result = check()
    print(digest(result))
    print(result['shared'])
    print(result['by_destination'])
