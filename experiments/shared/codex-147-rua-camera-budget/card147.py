"""Paired wall budgets for a fixed camera and command workload. Never a policy score."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

from run147 import HERE,LIMIT,MODES,VERSION,check_pair,encode,need,sha,skill

PILOT = '87ab3011ec7c849d7d0214bcc2f27a55940d96ac971a5d9ddf52a9327daa4554'


def describe(rows):
    totals = {k:sum(r[k] for r in rows) for k in ('requests','delivered','captures','hits','ticks','wall_ns',
              'wait_ns','grants','returns','direct_ticks')}
    return dict(**totals,episodes=len(rows),physical_end=sum(r['ticks']==280 for r in rows),
                terminal_reads=sum(max(0,r['delivered']-168) for r in rows),
                complete=sum(r['end']=='complete' for r in rows),completion=dict(Counter(r['end'] for r in rows)),
                timeouts=sum(r['end']!='complete' for r in rows),max_wall_ns=max(r['wall_ns'] for r in rows))


def timing(pairs):
    def diff(key):
        eligible = [(a[key],b[key]) for a,b in pairs if a[key]>0]
        need(len(eligible)==len(pairs),'zero baseline')
        return dict(lower=sum(a>b for a,b in eligible),higher=sum(a<b for a,b in eligible),
                    same=sum(a==b for a,b in eligible),
                    median_delta_ms=median((b-a)/1e6 for a,b in eligible) if eligible else None,
                    median_reduction_percent=median(100*(a-b)/a for a,b in eligible) if eligible else None)
    return dict(n=len(pairs),wall=diff('wall_ns'),wait=diff('wait_ns'))


def summarize(docs):
    by_mode = [{row['mode']:row for row in d['arms']} for d in docs]
    a,b = ([rows[m] for rows in by_mode] for m in MODES)
    pairs = list(zip(a,b,strict=True))
    def complete(order=None):
        return [pair for doc,pair in zip(docs,pairs,strict=True) if all(r['end']=='complete' for r in pair) and
                (order is None or doc['label']['order'][0]==order)]
    return dict(repeat=describe(a),cache=describe(b),both_complete=timing(complete()),
                by_first={m:timing(complete(m)) for m in MODES},
                gained=sum(x['end']!='complete' and y['end']=='complete' for x,y in pairs),
                lost=sum(x['end']=='complete' and y['end']!='complete' for x,y in pairs),
                same_ticks=sum(x['ticks']==y['ticks'] for x,y in pairs),
                compared_deliveries=sum(min(x['delivered'],y['delivered']) for x,y in pairs))


def aggregate(docs):
    need(len(docs)==20,'need all 20 pairs')
    keys = [check_pair(i,d) for i,d in enumerate(docs)]
    need(len(set(keys))==20,'duplicate runtime pair')
    return dict(version=VERSION,limit_ns=LIMIT,receipts=keys,independent_full_replays=len(docs),
                development=summarize(docs[:4]),transfer=summarize(docs[4:]),model_calls=0,policy_scores=0)


def pilot():
    doc = skill.read(HERE/'pilot.json',PILOT)
    need(check_pair(0,doc)==PILOT,'pilot drift')
    return doc


def publish(folder):
    need({p.name for p in folder.glob('*.json')}=={f'{i}.json' for i in range(1,20)},'incomplete or extra pairs')
    docs = [skill.read(folder/f'{i}.json') for i in range(1,20)]
    card = aggregate([pilot(),*docs])
    raw = encode(docs)+b'\n'
    with (HERE/'pairs.json.gz').open('xb') as f:
        f.write(gzip.compress(raw,mtime=0))
    skill.save(HERE/'card.json',card)


def check():
    raw = gzip.decompress((HERE/'pairs.json.gz').read_bytes())
    docs = json.loads(raw)
    need(raw==encode(docs)+b'\n','noncanonical pairs')
    card = aggregate([pilot(),*docs])
    need(encode(card)==encode(skill.read(HERE/'card.json')),'card drift')
    return card


def display(card):
    for split in ('development','transfer'):
        s = card[split]
        print('147 |',split,'| terminal delivery, repeat vs cache:',
              *(f"{s[m]['complete']}/{s[m]['episodes']}" for m in MODES),
              '| median paired wall reduction %, both complete:',s['both_complete']['wall']['median_reduction_percent'],
              '| no model calls or task scores')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    choice = ap.add_mutually_exclusive_group()
    choice.add_argument('--publish',type=Path)
    choice.add_argument('--fresh',type=Path,help='check your own measured timings, not numerical equality to ours')
    args = ap.parse_args()
    if args.publish:
        publish(args.publish)
    if args.fresh:
        report = aggregate([skill.read(args.fresh/str(i)/'pair.json') for i in range(20)])
    else:
        report = check()
    display(report)
    print(sha(encode(report)))
