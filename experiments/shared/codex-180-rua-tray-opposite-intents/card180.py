"""Count matched opposite-goal opportunities without adding any result to agent SR."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import bank180 as b
from bank180 import HERE, encode, judge, need, sha, skill
from vla_diag_rua_completion import fraction

PILOT = '65f6fe5339322ef092589bcc1c21689533190149d93b0070fc413e3d50a9d9b8'
LEDGER = '8d1f37c0f3687b0d93c7f2f4f09d82288648d239f87bf87e3fcf5d8e01989363'


def summarize(states,total):
    eligible = [s for s in states if s['eligible']]
    heights = [s['min_rise_m'] for s in eligible]
    fixed = {}
    for arm in b.ACTIONS:
        tables = [s['table'][arm] for s in eligible]
        fixed[arm] = dict(release=fraction(sum(x['release'] for x in tables),len(tables)),
                          retain=fraction(sum(x['retain'] for x in tables),len(tables)),
                          both=fraction(sum(all(x.values()) for x in tables),len(tables)))
    pairs = b.paired(states)
    unpaired = sorted({s['slot'] for s in states if s['visual']}-{i for pair in pairs for i in pair})
    return dict(reached=fraction(len(states),total),discriminating_given_reached=fraction(len(eligible),len(states)),
                discriminating_over_registered=fraction(len(eligible),total),
                failed_window=[s['slot'] for s in states if not s['eligible']],
                min_rise_range_m=[min(heights),max(heights)] if heights else None,fixed=fixed,
                unique_support=sum(s['visual'] for s in states),visual_pairs=pairs,unpaired=unpaired)


def recount(docs):
    spec = b.locked()
    need(encode(b.freeze())==encode(spec) and len(docs)==b.N and sha(encode(docs[0]))==PILOT,'unexpected sources')
    states = [judge(i,d) for i,d in enumerate(docs)]
    report = dict(plan=b.PIN,parent=b.PARENT,protocol=b.PROTOCOL,states=states,receipts=sha(encode(docs)),
                  excluded=dict(Counter(r['reason'] for r in spec['excluded'])),regraded=2*len(states),
                  replay_ticks=560*len(states),new_physical_trials=0,policy_calls=0)
    for name,layouts in skill.SPLITS.items():
        group = [s for s in states if s['layout'] in layouts]
        panel = summarize(group,8*len(layouts))
        panel['rooms'] = {r:summarize([s for s in group if s['room']==r],4*len(layouts)) for r in skill.ROOMS}
        need(sum(len(v['visual_pairs']) for v in panel['rooms'].values())==len(panel['visual_pairs']),
             'crossed workspace pair')
        report[name] = panel
    return report


def archived():
    first = skill.read(HERE/'pilot.json')
    raw = gzip.decompress((HERE/'remaining.json.gz').read_bytes())
    rest = json.loads(raw)
    need(raw==encode(rest)+b'\n' and sha(encode([first,*rest]))==LEDGER,'window drift')
    card = recount([first,*rest])
    need(encode(card)==encode(skill.read(HERE/'card.json')),'card drift')
    return card


def display(card):
    print('180 | two opposite physical goals; no new actions or policy calls')
    for name in ('dev','transfer'):
        p = card[name]
        print(name,'| registered',p['reached']['d'],'| reached',p['reached']['n'],'| discriminating',
              p['discriminating_given_reached']['n'],'| matched visual pairs',len(p['visual_pairs']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export',type=Path,help='directory of previously committed replay receipts')
    a = parser.parse_args()
    if a.export:
        docs = [skill.read(a.export/f'{i}.json') for i in range(b.N)]
        card = recount(docs)
        need(card['receipts']==LEDGER,'unexpected receipt ledger')
        with (HERE/'remaining.json.gz').open('xb') as output:
            output.write(gzip.compress(encode(docs[1:])+b'\n',mtime=0))
        b.live.save(HERE/'card.json',card)
    display(archived())
