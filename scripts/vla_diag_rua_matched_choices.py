"""Pair two supervisors' six-order answers at identical hand-backs. No simulator or model calls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_unselected as panel
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vla_diag_rua_unselected as panel

VERSION = 'rua-matched-choices-v1'
WORDS, ORDERS = panel.menu.WORDS, panel.menu.ORDERS
NAMES = [*panel.NAMES, panel.RULE]
need = panel.need


def paired(pairs):
    """Paired binary responses, not a difference of marginal rates. None is unresolved."""
    counts = Counter(pairs)
    good = sum(n for k,n in counts.items() if None not in k)
    return dict(both=counts[True,True], left_only=counts[True,False],
                right_only=counts[False,True], neither=counts[False,False],
                resolved=good, unresolved=sum(counts.values())-good)


def transition(pairs):
    counts = Counter(pairs)
    table = {x:{y:counts[x,y] for y in WORDS} for x in WORDS}
    valid = sum(sum(row.values()) for row in table.values())
    added = table['HOLD']['SAME'] + table['HOLD']['SWITCH']
    saved = table['SAME']['HOLD'] + table['SWITCH']['HOLD']
    switched = table['SWITCH']['SAME'] + table['SAME']['SWITCH']
    need(added+saved+switched == valid-sum(table[w][w] for w in WORDS), 'unclassified transition')
    return dict(matrix=table, resolved=valid, unresolved=sum(counts.values())-valid,
                added_retry=added, removed_retry=saved, changed_controller=switched)


def response(seq, gray):
    word, fallback = panel.vote(seq)
    valid = word!='INVALID'
    observed = [*seq, word]
    control = [*gray, panel.vote(gray)[0]]

    def changed(a,b):
        return None if 'INVALID' in (a,b) else a!=b

    position = None
    if valid:
        position = len({order.index(w) for order,w in zip(ORDERS,seq,strict=True)})==1
    return dict(fixed_action=len(set(seq))==1 if valid else None, fixed_position=position,
                fallback=fallback if valid else None, majority=valid and not fallback,
                actions=observed, swaps=[changed(seq[i],seq[i+3]) for i in range(3)],
                vs_gray=[changed(x,y) for x,y in zip(observed,control,strict=True)])


def compare(manifest, pin, packets, left, right):
    """Use evaluator-verified packet hashes and raw response rows, not claimed action totals."""
    actual, questions, cells = panel.register(manifest)
    need(pin==actual, 'different hand-back panel')

    def side(rows):
        answers = panel.balance.answers(questions,packets,rows)
        def sequence(cell, view):
            return [answers[cell[view,i]] for i in range(6)]
        grid = [response(sequence(c,'observed'),sequence(c,'gray')) for c in cells]
        info = dict(invalid_questions=sum(w=='INVALID' for w in answers.values()),
                    recorded_wait_ns=sum(r['wait_ns'] for r in rows))
        return grid,info

    a,first = side(left)
    b,second = side(right)
    matched = list(zip(a,b,strict=True))
    flags = {k:paired((x[k],y[k]) for x,y in matched) for k in ('fixed_action','fixed_position','fallback')}
    swaps = {w:paired((x['swaps'][i],y['swaps'][i]) for x,y in matched) for i,w in enumerate(WORDS)}
    menus = {}
    for i,name in enumerate(NAMES):
        menus[name] = transition((x['actions'][i], y['actions'][i]) for x,y in matched)
        menus[name]['vs_gray'] = paired((x['vs_gray'][i],y['vs_gray'][i]) for x,y in matched)
    direct = transition((x['actions'][-1],y['actions'][-1]) for x,y in matched
                        if x['majority'] and y['majority'])
    need(direct['resolved']==flags['fallback']['neither'], 'fallback counted as a majority')
    return dict(schema=VERSION, pin=actual, returns=len(cells), unique_packets=len(questions),
                left=first, right=second, **flags, swapped_tail=swaps, menus=menus,
                both_majorities=direct, physical_score=None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path, help='the frozen six-order returns.json and .rgb files')
    p.add_argument('--pin', required=True, help='pin from vla_diag_rua_unselected.py freeze')
    p.add_argument('--left', type=Path, required=True, help='first worker session/answers.json')
    p.add_argument('--right', type=Path, required=True, help='second worker session/answers.json')
    args = p.parse_args()
    folder = args.folder.resolve(strict=True)
    path = folder/'returns.json'
    need(path.resolve(strict=True)==path and path.is_file(), 'unexpected manifest link')
    manifest = panel.read(path)
    pin,qs,_ = panel.register(manifest)
    need(pin==args.pin, 'different hand-back panel')
    pixels = panel.balance.returns.load_pixels(folder,qs)
    packets = {k:panel.api.digest(panel.api.payload(q,pixels)[:-1]) for k,q in qs.items()}
    report = compare(manifest,pin,packets,panel.read(args.left),panel.read(args.right))
    print(json.dumps(report,sort_keys=True,indent=2))


if __name__=='__main__':
    main()
