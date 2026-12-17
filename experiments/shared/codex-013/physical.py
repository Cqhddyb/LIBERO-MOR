"""Recalculate 013 physical distances and events from public records. Standard library only."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'codex-012'
sys.path.insert(0, str(PREV))
from protocol12 import BRANCHES, STEPS, groups
from summarize import CELLS, MODELS, report


def dropped(s):
    return s['contacts'].endswith('000') and s['descent_mm'] >= 50


def distances(base, s):
    # A rotation through theta has Frobenius distance 2 sqrt(2) sin(theta/2) from I.
    d = math.dist(base['mat'], s['mat']) / math.sqrt(8)
    return dict(hand_mm=1000 * math.dist(base['xyz'], s['xyz']),
                hand_deg=math.degrees(2 * math.asin(min(d, 1.))),
                fingers_mm=1000 * math.dist(base['grip'], s['grip']),
                target_mm=1000 * math.dist(base['target'], s['target']))


def check_arms(point, prev, t):
    assert all(point[k] == prev[k] for k in ('state','prefix'))
    arms = point['arms']
    assert tuple(arms) == BRANCHES + (('open1','open2','open4','open8') if t == 110 else ())
    assert arms['repeat'] == arms['clean']
    identical = {}
    for name, s in arms.items():
        source = prev['branches'][name if name in BRANCHES else 'clean']
        assert s['policy'] == source['sha']
        assert re.fullmatch('[0-3]{8}', s['contacts']) and math.isfinite(s['descent_mm'])
        for k, length in [('xyz',3), ('mat',9), ('target',3), ('grip',2)]:
            assert len(s[k]) == length and all(math.isfinite(v) for v in s[k])
        for k in ('trace','sent','policy'):
            assert re.fullmatch('[0-9a-f]{64}', s[k])
        if name in BRANCHES:
            assert s['policy'] == s['sent'] and s['overwritten'] == 0 and s['switches'] == source['switches']
        else:
            assert s['overwritten'] == s['steps_vs_clean'] <= int(name[4:])
        assert (s['overwritten'] == 0) == (s['policy'] == s['sent'])
        assert (s['steps_vs_clean'] == 0) == (arms['clean']['sent'] == s['sent'])
        assert 0 <= s['switches'] <= s['steps_vs_clean'] <= 8
        physical = [s[k] for k in ('trace','contacts','descent_mm','xyz','mat','target','grip')]
        assert identical.setdefault(s['sent'], physical) == physical


def collect(root, ref, stage):
    grouped = defaultdict(list)
    assert len(list(root.glob('*.json'))) == len(groups(stage))*len(CELLS)*len(MODELS)
    for model in MODELS:
        for i,j in groups(stage):
            stem = f'{model}-{i}-{j}'
            earlier = json.loads((ref / (stem+'.json')).read_bytes())
            assert earlier['name'] == model and earlier['index'] == j
            for n, cell in enumerate(CELLS):
                doc = json.loads((root / f'{stem}-{cell}.json').read_bytes())
                row = earlier['rows'][n]
                assert doc['task'] == earlier['task'] and doc['cell'] == row['cell'] == cell
                assert doc['model'] == model and doc['index'] == j and doc['target'] == row['target']
                assert tuple(doc['checkpoints']) == tuple(map(str, STEPS))
                for t in STEPS:
                    p = doc['checkpoints'][str(t)]
                    check_arms(p, row['checkpoints'][str(t)], t)
                    for arm, s in p['arms'].items():
                        grouped[model,t,arm].append((p['arms']['clean'], s))
    return grouped


def summary(grouped):
    for (model,t,arm), pairs in grouped.items():
        metrics = [distances(base, s) for base, s in pairs]
        row = dict(model=model, step=t, branch=arm, n=len(pairs),
                   policy_changed=sum(b['policy'] != s['policy'] for b,s in pairs),
                   override_blocks=sum(s['overwritten'] > 0 for b,s in pairs),
                   override_steps=sum(s['overwritten'] for b,s in pairs),
                   switch_blocks=sum(s['switches'] > 0 for b,s in pairs),
                   **{k: round(median(r[k] for r in metrics), 6) for k in metrics[0]})
        if t == 110:
            row.update(held=sum(s['contacts'].endswith('333') for _,s in pairs),
                       drop=sum(dropped(s) for _,s in pairs),
                       added=sum(dropped(s) and not dropped(b) for b,s in pairs),
                       removed=sum(dropped(b) and not dropped(s) for b,s in pairs))
        else:
            row.update(held='',drop='',added='',removed='')
        yield row


def main():
    if not __debug__:
        raise RuntimeError('Use Python without -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('--root', type=Path, default=HERE)
    p.add_argument('--ref', type=Path, default=PREV)
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    root = args.root / args.stage
    grouped = collect(root, args.ref / args.stage, args.stage)
    content = report(summary(grouped))
    path = root / 'physical.csv'
    if args.write:
        path.write_bytes(content.encode())
    else:
        assert path.read_text(encoding='utf-8') == content
    print(args.stage, 'windows:', sum(map(len, grouped.values())))


if __name__ == '__main__':
    main()
