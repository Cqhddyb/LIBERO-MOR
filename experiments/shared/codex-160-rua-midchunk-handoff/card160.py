"""Recount the fixed-command hand-back control, with no policy, tapes or simulator."""
from __future__ import annotations

from collections import Counter
import gzip
import json

import run160 as r
from run160 import HERE, encode, need, read, sha

PILOT = '963509d5ffbd86ef2cea0b3a8ba9955146823476ea3df9e881724577f53714bd'
REST = '5277d4e0f0ec7efe48f454595d2143c09986a4614dade85abbe803dd1620b0f0'


def parts():
    pilot = read(HERE/'pilot.json',PILOT)
    raw = gzip.decompress((HERE/'rest.json.gz').read_bytes())
    rest = json.loads(raw)
    need(raw==encode(rest)+b'\n' and sha(raw)==REST, 'changed remaining receipts')
    return pilot,rest


def summarize(rows):
    counts = Counter()
    for record in rows:
        v = record['run']
        counts.update(dict(replays=1,ticks=v['ticks'],tickets=v['tickets'],
                           stale_rejections=int(v['stale_rejected']), grants=v['returned'],
                           with_ticks_left=v['actionable'], terminal_grants=v['returned']-v['actionable'],
                           physical_matches=int(record['proof'] is not None)))
    return dict(counts)


def build(pilot,rest):
    need(r.check(pilot,True)==PILOT and r.check(rest,False)==REST, 'changed dispatch receipts')
    rows = pilot+rest
    need(len({row['job']['key'] for row in rows})==len(rows)==744, 'repeated control')
    result = dict(profile=r.audit.PROFILE,parent=r.SOURCE,pilot=PILOT,rest=REST,source_queries=47,
                  source_chunk=12,cut_after_tick=280,split_lengths=[4,8],last_length=8,
                  new_policy_calls=0,new_policy_trials=0)
    plan = r.records()[0]
    for layer in r.LAYERS:
        sub = [row for row in rows if row['job']['layer']==layer]
        by_path = {k:summarize([v for v in sub if v['job']['path']==k]) for k in r.audit.PATHS}
        slots = {row['job']['slot'] for row in sub}
        workspace = Counter(r.bank.SCENES[plan['jobs'][i]['scene']].arena for i in slots)
        result[layer] = dict(sources=len(slots), workspace_sources=dict(workspace), by_path=by_path,
                             **summarize(sub))
    return result


def check():
    card = build(*parts())
    need(encode(card)==encode(read(HERE/'card.json')), 'changed hand-back totals')
    return card


def display(card):
    for layer in r.LAYERS:
        d = card[layer]
        evidence = 'no simulator' if layer=='transport' else f"physical matches {d['physical_matches']}/{d['replays']}"
        print('160 |',layer,'| source tapes',d['sources'],'| paths',d['replays'],'|',evidence,
              '| grants returned',d['grants'],'| with ticks left',d['with_ticks_left'],
              '| stale tickets denied',d['stale_rejections'],'| no new policy trials')


if __name__=='__main__':
    c = check()
    display(c)
    print(sha(encode(c)+b'\n'))
