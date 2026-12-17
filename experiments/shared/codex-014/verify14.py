"""Verify pair provenance, action hashes and the two feedback endpoints."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-013', 'codex-012')]
from physical import dropped
from summarize import CELLS, MODELS, report, hashes
from protocol12 import EPS, groups, block_metrics


def archive_check(array, row):
    import numpy as np
    h = row['h']
    assert array.shape == (3,h+40,7) and array.dtype == np.float32
    assert np.isfinite(array).all() and np.abs(array).max() <= 1.000001
    for name, a in zip('ABC', array, strict=True):
        r = row['paths'][name]
        sent = a.copy()
        if name != 'A':
            sent[:8,6] = -1
        for k,v in [('first',a[:8]), ('sent8',sent[:8]), ('queue',a[:h]), ('next8',a[h:h+8]),
                    ('policy',a), ('commands',sent)]:
            assert hashlib.sha256(v.tobytes()).hexdigest() == r[k]
    assert row['response'] == block_metrics(array[1,h:h+8],array[2,h:h+8])


def check_row(row, old, prev, h):
    assert row['h'] == h and row['state'] == old['state']
    assert row['seed'] == prev['seed'] and row['target'] == prev['target']
    assert tuple(row['paths']) == tuple('ABC')
    a,b,c = row['paths'].values()
    assert a['queue'] == b['queue'] == c['queue'] and b['prefix'] == c['prefix']
    assert b['observed'] == c['observed'] == b['shown']
    assert a['observed'] == a['shown'] == c['shown'] and a['next8'] == c['next8']
    assert a['commands'] == a['policy']
    for name,r in row['paths'].items():
        ref = old['arms']['clean' if name == 'A' else 'open8']
        assert (r['first'],r['sent8'],r['trace8']) == (ref['policy'],ref['sent'],ref['trace'])
        assert r['contacts'][:8] == ref['contacts'] and len(r['contacts']) == h+40
        assert re.fullmatch('[0-3]+',r['contacts']) and len(r['observed']) == 5
        hashes([*r['observed'], r['prefix'], r['queue'],r['next8'],r['commands'],r['policy']])
        for offset in (8,40):
            e = r['endpoints'][str(offset)]
            assert e['held'] == (r['contacts'][h+offset-3:h+offset] == '333')
            for k in ('hand','target'):
                assert len(e[k]) == 3 and all(math.isfinite(x) for x in e[k])
    score = row['response']
    assert score['sha'] == b['next8'] and 0 <= score['switches'] <= 8
    assert 0 <= score['max_abs'] <= 2.000002 and 0 <= score['translation'] <= 3.465
    if b['next8'] == c['next8']:
        assert score['max_abs'] == 0 and score['switches'] == 0


def collect(stage, model, root, ref13, ref12, archives):
    rows = []
    for i,j in groups(stage):
        stem = f'{model}-{i}-{j}'
        doc = json.loads((root / (stem+'.json')).read_bytes())
        prior = json.loads((ref12 / (stem+'.json')).read_bytes())
        assert all(doc[k] == prior[k] for k in ('name','task','index','policy'))
        assert [r['cell'] for r in doc['rows']] == list(CELLS)
        for r,prev in zip(doc['rows'],prior['rows'],strict=True):
            cell = r['cell']
            link = json.loads((ref13 / f'{stem}-{cell}.json').read_bytes())
            assert link['cell'] == prev['cell'] == cell and link['task'] == doc['task']
            old = link['checkpoints']['110']
            check_row(r, old, prev, 10 if model == 'smol' else 8)
            if archives:
                import numpy as np
                with np.load(root / (stem+'.npz'), allow_pickle=False) as f:
                    archive_check(f[cell], r)
            rows.append((r, dropped(old['arms']['open8'])))
    return rows


def summarize(model, data):
    for subset in ('all','confirmed'):
        rows = [r for r,flag in data if subset == 'all' or flag]
        if not rows:
            continue
        for t in ('8','40'):
            end = {k: [r['paths'][k]['endpoints'][t] for r in rows] for k in 'ABC'}
            mm = {k:[1000*math.dist(e['hand'],e['target']) for e in v] for k,v in end.items()}
            delta = [c-b for b,c in zip(mm['B'],mm['C'],strict=True)]
            pairs = list(zip(end['B'],end['C'],strict=True))
            yield dict(model=model, subset=subset, after=t, n=len(rows),
                       input_changed=sum(r['paths']['B']['shown'] != r['paths']['C']['shown'] for r in rows),
                       response_changed=sum(r['response']['max_abs'] > EPS for r in rows),
                       translation=round(median(r['response']['translation'] for r in rows),6),
                       switch_blocks=sum(r['response']['switches'] > 0 for r in rows),
                       **{k+'_mm':round(median(v),6) for k,v in mm.items()},
                       paired_C_minus_B_mm=round(median(delta),6),
                       closer=sum(x>1 for x in delta), farther=sum(x< -1 for x in delta),
                       within_1mm=sum(abs(x)<=1 for x in delta),
                       **{k+'_held':sum(e['held'] for e in v) for k,v in end.items()},
                       gained=sum(b['held'] and not c['held'] for b,c in pairs),
                       lost=sum(c['held'] and not b['held'] for b,c in pairs))


def main():
    if not __debug__:
        raise RuntimeError('Use Python without -O')
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['dev','diagnostic'])
    parser.add_argument('--private',type=Path,help='parent of phase12/13/14 with private NPZs')
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    root, ref13, ref12 = [(args.private / f'phase{i}' if args.private else HERE.parent / f'codex-0{i}') / args.stage
                          for i in (14,13,12)]
    assert len(list(root.glob('*.json'))) == len(groups(args.stage))*len(MODELS)
    summaries = []
    for m in MODELS:
        rows = collect(args.stage, m, root, ref13, ref12, args.private is not None)
        summaries.extend(summarize(m,rows))
    csv = report(summaries)
    if args.write:
        (root / 'feedback.csv').write_bytes(csv.encode())
    else:
        assert (root / 'feedback.csv').read_text(encoding='utf-8') == csv
    print(args.stage, 'trajectories:', len(groups(args.stage))*24, 'archives:', args.private is not None)


if __name__ == '__main__':
    main()
