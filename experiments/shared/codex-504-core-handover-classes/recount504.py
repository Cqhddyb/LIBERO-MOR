"""Review exact Core handover agreement before forming fixed, paired recovery panels."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-503-core-recovery-clock')]
import plan504 as plan
from plan504 import tool, need, pin, decode, a, MIDS, REF
import recount503 as old
import recount486 as requests

PROOF = 'cd9371b340d21b481f3e80db6438671cba30b44b6579b4ced5cce05f560fe4c9'
PREVIOUS = '27d8dfaadd10f4e9ea61fcbb08209160c19eea275efb923ee41216df1d7cb52c'
REFERENCE = HERE/'report.json'
BASE, ADDED = tuple(a.BASE), tuple(a.SHARDS)


def inputs():
    eps, _, _, layout = plan.inputs()
    doc = decode((HERE/'classes.json').read_bytes())
    need(pin(doc) == PROOF and doc == plan.seal(doc['classes']), 'class projection')
    masks = plan.validate(layout, doc['classes'])
    labels = dict(zip(doc['order'], doc['classes'], strict=True))
    need(pin(old.build()) == pin(decode(old.REFERENCE.read_bytes())) == PREVIOUS, '503 report')
    original, ledger, firsts, triples, side = old.inputs()
    check, pairs, _, _, change = requests.inputs()
    need(eps == original == check, 'different schedule')
    loc = {e['episode_id']: i for i,e in enumerate(eps)}
    panels, hands = {}, {}
    for m in MIDS:
        values = labels[m]
        if change[m] is not None:
            for (x,y,_), fields in zip(pairs.values(),change[m],strict=True):
                i,j = (loc[e['episode_id']] for e in (x,y))
                need(fields[0] is True and values[i] is not None and values[i] == values[j], '486 handover')
        panel, starts = panels[m], hands[m] = {}, {}
        for (g, specs), extra in zip(triples.items(), side['models'][m], strict=True):
            ids = [loc[e['episode_id']] for e in specs]
            states = {values[i] for i in ids}
            need(extra[0] is True and len(states) == 1 and None not in states, '503 handover')
            starts[g] = states.pop()
            output = [old.history.unpack(firsts[m]['rows'][i], eps[i], ledger[m]['core'][i]) for i in ids]
            panel[g] = old.report.trial(specs, [ev for ev,_ in output], output[2][1]['probe_events'], extra)
    need([len({hands[m][g] for m in MIDS}) == 1 for g in triples] == side['common_start'],
         '503 cross-participant handover')
    return eps, masks, labels, triples, panels, hands


def joint(bits):
    return dict(each=[sum(col) for col in zip(*bits,strict=True)], all=sum(all(row) for row in bits),
                none=sum(not any(row) for row in bits),
                only=[sum(row[j] and sum(row)==1 for row in bits) for j in range(len(bits[0]))])


def recovery(names, triples, panels, hands):
    aligned = [g for g in triples if len({hands[m][g] for m in names})==1]
    confirmed = [g for g in aligned if all(panels[m][g].drop for m in names)]
    common = [g for g in confirmed if all(panels[m][g].at(60)['full'] for m in names)]
    clean = [g for g in common if all(panels[m][g].clean['strict'] for m in names)]
    def flag(fn):
        return joint([[fn(panels[m][g]) for m in names] for g in common])
    events = None
    if common:
        events = dict(hit=flag(lambda x:x.at(60)['hit']),
                      hit_and_strict=flag(lambda x:x.at(60)['hit'] and x.slip['strict']),
                      strict=flag(lambda x:x.slip['strict']))
    task = {g:e[0]['task_uid'] for g,e in triples.items()}
    return dict(participants=list(names), same_start=len(aligned), confirmed=len(confirmed),
                full=len(common), also_clean=len(clean), groups=common, events=events,
                by_task={t:sum(task[g]==t for g in common) for t in sorted(set(task.values()))})


def compare(eps, names, labels):
    rows = [labels[m] for m in names]
    return dict(participants=list(names), overall=tool.block(rows, range(len(eps))),
                by_probe={p:tool.block(rows, [i for i,e in enumerate(eps) if e['probe']==p])
                          for p in sorted({e['probe'] for e in eps})})


def build():
    eps, masks, labels, triples, panels, hands = inputs()
    def native(items):
        return {m:items[m] for m in MIDS}
    doc = tool.study(eps,native(labels),native(masks))
    sets = [BASE, ADDED, *combinations(MIDS,2)]
    matches = [recovery(names, triples, panels, hands) for names in sets]
    return dict(proof=PROOF, source_clock=PREVIOUS, additional_rollouts=0, native=doc,
                batches=[compare(eps, group, labels) for group in (BASE, ADDED)],
                external_only=[compare(eps,(m,REF),labels) for m in MIDS],
                deadline=60, recovery=matches)


def show(data):
    print(tool.display(data['native']))
    for r in data['batches'] + data['external_only']:
        print('+'.join(r['participants']), r['overall'], 'clean', r['by_probe']['s0'])
    print('H+60: aligned, confirmed, full, also clean | on time, on time and strict, strict')
    for r in data['recovery']:
        if r['events'] is None and len(r['participants'])==2:
            continue
        print('+'.join(r['participants']), r['same_start'],r['confirmed'],r['full'],r['also_clean'],
              [r['events'][k]['each'] for k in ('hit','hit_and_strict','strict')] if r['events'] else None)
    print('Canonical SHA-256:', pin(data))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new', type=Path, help='write a new file, never replace an existing report')
    args = cli.parse_args()
    data = build()
    if args.new:
        with args.new.open('xb') as f:
            f.write(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n')
    else:
        need(pin(data) == pin(decode(REFERENCE.read_bytes())), 'report drift')
    show(data)
