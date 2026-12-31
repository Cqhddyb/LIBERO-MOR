"""Compare return-sensitive first decisions without moving the robot, second answer or goal.

Control mode never opens participant files. Participant mode requires a separately published
complete index and report; the original scorer checks every block before any diagnostic join.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PANEL = HERE.parent/'codex-332-rua-tabletop-transfer'
sys.path[:0] = [str(PANEL), str(HERE.parent/'codex-324-rua-text-baseline')]
import score332 as live
import score324 as text
from score332 import b, pin, need

TEXT = '1391e948ae192fd90814925fa327ebf8b0e2d6aed0848382f7a1e14289425edc'
PARENT = '86565b1241432be2df9ad5756d0a6d3ca5da2020ac79ed1736eae5194dec10ff'
CHOICES = ('wait', 'retry', 'invalid')
SURFACES = ('main', 'kitchen', 'living', 'study')


def controls():
    live.check332.verify()
    tab = b.r.reference.card.grid(live.receive.reference())
    qs, choices = text.commitments()
    need(pin(qs) == pin([b.r.original(q) for q,_,_ in b.inputs()]) == b.r.INPUTS, 'different roster')
    records = text.bind(qs, choices, tab)
    known = text.panel.read(text.HERE/'transfer.json')
    need(pin(known) == TEXT and text.CONTROLS == live.receive.CONTROLS, 'wrong reference')
    groups = live.required(tab)
    labels = {}
    for q,ticket,_ in b.inputs():
        _, surface, a, c = ticket['scene'].split('--')
        labels[q['slot'],q['goal'],q['initial']] = (surface, (a,c))
    need(len(labels) == 640 and len({obj for _,obj in labels.values()}) == 44 and
         set(labels) == set(records) and set(s for s,_ in labels.values()) == set(SURFACES), 'bad panel')
    for m in live.METRICS:
        need(text.summarize(records, m) == known['groups']['all']['outcomes'][m], 'rule drift')
    return tab, groups, labels, records


def choice(flags):
    states = [flags[k] for k in ('hold','retry','invalid_first')]
    need(all(type(v) is bool for v in states) and sum(states) == 1, 'ambiguous first choice')
    return CHOICES[states.index(True)]


def direction(pair, starts, metric):
    """Each recipient keeps its own start. Only first-action labels are permuted."""
    need(len(pair) == len(starts) == 2 and all(x in CHOICES for x in pair), 'invalid pair')
    def hits(actions):
        return tuple(row['outcomes'][action][metric] if action != 'invalid' else False
                     for row, action in zip(starts,actions,strict=True))
    selected, exchanged = hits(pair), hits(pair[::-1])
    kind = 'invalid' if 'invalid' in pair else 'same' if pair[0] == pair[1] else 'opposite'
    orientation = None
    if live.OP.category([s['paths'] for s in starts], metric) == 'must_switch':
        orientation = kind
        if kind == 'opposite':
            orientation = 'aligned' if all(selected) else 'reversed'
        need(all(selected) == (orientation == 'aligned') and all(exchanged) == (orientation == 'reversed'),
             'switch direction contradicts controls')
    return selected, exchanged, kind, orientation


def transition(before, after):
    need(len(before) == len(after) and all(type(v) is bool for v in (*before,*after)), 'incomplete pair')
    return dict(n=len(before), before=sum(before), after=sum(after),
                **text.differences(after, before))


def summarize(keys, labels, records, choices, required, metric, flags=None):
    pairs = defaultdict(list)
    for k in keys:
        pairs[k[:2]].append(k)
    seen, moved, hits, exchanged, rule, actual = [], [], [], [], [], []
    kinds, orient, contributors = Counter(), Counter(), set()
    n_unresolved = 0
    for _, ids in sorted(pairs.items()):
        need(len(ids) == 2 and {k[2] for k in ids} == set(live.H.base.GOALS) and
             len({labels[k] for k in ids}) == len({records[k]['text'] for k in ids}) == 1, 'mixed pair')
        starts = [records[k] for k in ids]
        selected = [choices[k] for k in ids]
        a, bswap, kind, orientation = direction(selected, starts, metric)
        need((orientation is not None) == (frozenset(ids) in required), 'wrong opportunities')
        if orientation:
            orient[orientation] += 1
            contributors.add(labels[ids[0]][1])
        kinds[kind] += 1
        n_unresolved += any(s['paths']['start'] not in ('ready','wrong_bin') for s in starts)
        seen.extend(selected)
        moved.extend(selected[::-1])
        hits.extend(a)
        exchanged.extend(bswap)
        rule.extend(s['outcomes']['text'][metric] for s in starts)
        if flags is not None:
            for k, hit in zip(ids,a,strict=True):
                f = flags[k]
                actual.append(f[metric])
                need((not f['second_ok'] or hit == f[metric]) and
                     (not f['invalid_first'] or not (hit or f[metric])), 'actual route mismatch')
    need(Counter(seen) == Counter(moved), 'action total changed')
    both = lambda seq: [x and y for x,y in zip(seq[::2],seq[1::2],strict=True)]
    result = dict(first={k:seen.count(k) for k in CHOICES},
                  pairs={k:kinds[k] for k in ('same','opposite','invalid')},
                  unresolved_placement_pairs=n_unresolved,
                  required=dict(n=sum(orient.values()), object_pairs=len(contributors),
                      **{k:orient[k] for k in ('aligned','reversed','same','invalid')}),
                  assigned_to_exchanged=transition(hits,exchanged),
                  dual_assigned_to_exchanged=transition(both(hits),both(exchanged)),
                  text_to_assigned=transition(rule,hits))
    if flags is not None:
        result['actual_to_assigned'] = transition(actual,hits)
    return result


def diagnostic(groups, labels, records, flags=None, primary=None):
    source = flags is not None
    need(source == (primary is not None), 'missing primary report')
    need(set(labels) == set(records) and len(records) == 640, 'refuse partial panel')
    if source:
        need(set(flags) == set(records), 'missing positions')
    decisions = {k:choice(flags[k]) if source else row['choice'] for k,row in records.items()}
    results = {}
    for m in live.METRICS:
        required = {frozenset(group) for group in groups['fixed_goal'][m]}
        out = {}
        for surface in ('all', *SURFACES):
            keys = [k for k in records if surface == 'all' or labels[k][0] == surface]
            out[surface] = summarize(keys, labels, records, decisions, required, m, flags)
        full = out['all']
        need(full['required']['n'] == len(required) == sum(out[s]['required']['n'] for s in SURFACES),
             'switch coverage')
        for field in ('assigned_to_exchanged','dual_assigned_to_exchanged','text_to_assigned'):
            for key in ('n','before','after','gain','loss'):
                need(full[field][key] == sum(out[s][field][key] for s in SURFACES), 'table totals')
        if source:
            target = primary['required']['fixed_goal'][m]
            need(full['actual_to_assigned']['before'] == primary['score']['total'][m] and
                 full['required']['n'] == target['n'] and full['required']['aligned'] == target['first_ok'] and
                 full['first']['invalid'] == primary['score']['total']['invalid_first'] and
                 full['first']['retry'] == primary['score']['total']['retry'], 'primary mismatch')
        else:
            need(full['pairs']['same'] == 320 and full['required']['same'] == len(required) and
                 full['assigned_to_exchanged']['gain'] == full['assigned_to_exchanged']['loss'] == 0,
                 'text changed within a pair')
        results[m] = out
    return results


def build(index=None, seal=None, report=None, report_pin=None):
    if index is not None:
        need(seal and report and report_pin, 'complete authorized report required')
        index = json.loads(index.read_bytes(), object_pairs_hook=b.wire.strict_object)
        primary = json.loads(report.read_bytes(), object_pairs_hook=b.wire.strict_object)
        need(live.sealed_index(index, seal) == '8B' and index['parent'] == PARENT and
             primary['index'] == seal and primary['parent'] == PARENT and pin(primary) == report_pin,
             'unauthorized cohort')
        for i in range(40):
            root = PANEL/'receipts'/f'8b-{i:02d}'
            need(all((root/f).is_file() for f in ('ledger.json.gz','worker.json.gz','receipt.json.gz','report.json')),
                 'incomplete archive')
    else:
        need(seal is None and report is None and report_pin is None, 'control mode only')
    tab, groups, labels, records = controls()
    result = dict(schema='rua-first-return-exchange-v1', roster=b.PANEL, text=TEXT,
                  controls=text.CONTROLS, participant_score=None, physical_trials=0, new_model_calls=0,
                  instruction_only=diagnostic(groups,labels,records))
    if index is not None:
        observed, flags, _ = live.participant(PANEL/'receipts',index,seal,tab,groups)
        need(pin(observed) == report_pin, 'failed independent complete-cohort recount')
        result.update(index=seal, primary=report_pin,
                      first_decision=diagnostic(groups,labels,records,flags,observed))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path)
    parser.add_argument('--seal')
    parser.add_argument('--report', type=Path)
    parser.add_argument('--report-pin')
    parser.add_argument('--save-new', type=Path)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    doc = build(args.index,args.seal,args.report,args.report_pin)
    encoded = json.dumps(doc, sort_keys=True, allow_nan=False, indent=2).encode()+b'\n'
    if args.verify:
        need(args.verify.read_bytes().replace(b'\r\n',b'\n') == encoded, 'changed output')
    if args.save_new:
        with args.save_new.open('xb') as f:
            f.write(encoded)
    print(pin(doc))
    for m, cells in doc.get('first_decision',doc['instruction_only']).items():
        print(m, cells['all'])
