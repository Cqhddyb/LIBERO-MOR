"""Independent standard-library replay of event streams and matched comparisons."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'codex-006'
MODELS = ('intact', 'smol', 'oft')
CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
EVENTS = ('near', 'touch', 'held', 'lift', 'carry', 'inside', 'free_in')


def decode(r):
    assert r['complete'] and r['observed_steps'] == r['horizon'] == 280
    runs = r['runs']
    assert all(type(n) is int and 0 < n <= 280 and type(x) is int and 0 <= x < 65536 for n, x in runs)
    assert sum(n for n, _ in runs) == 280
    frames = [x for n, x in runs for _ in range(n)]
    objects = {}
    for j, obj in enumerate('AB'):
        event = {key: {t for t, x in enumerate(frames, 1) if x & (1 << (7*j+i))}
                 for i, key in enumerate(EVENTS)}
        assert event['carry'] <= event['lift'] <= event['held'] <= event['touch']
        assert event['free_in'] == {t for t in event['inside'] if not frames[t-1] & (1 << 15)}
        assert all(t-2 in event['touch'] and t-1 in event['touch'] for t in event['held'])
        objects[obj] = event
    both = objects['A']['held'] | objects['B']['held']
    other = {t for t, x in enumerate(frames, 1) if x & (1 << 14)}
    t = min(both | other, default=None)
    choices = [k for k in 'AB' if t in objects[k]['held']]
    first = 'none' if t is None else choices[0] if t not in other and len(choices) == 1 else 'other'
    assert (first, t) == (r['first_grasp'], r['grasp_t'])
    key = r['cell'][-1]
    a, b = objects[key], objects['B' if key == 'A' else 'A']
    assert min(a['inside'], default=None) == r['t_new']
    assert min(b['inside'], default=None) == r['t_old']
    tail = 280 - max(set(range(1, 281)) - a['free_in'], default=0)
    assert tail == r['tail'] and (tail >= 10) == r['stable']
    lifted = min(a['lift'], default=281)
    outside = set(range(lifted + 1, 281)) - a['touch'] - a['inside']
    loss = min((i for i in outside if i-1 in outside and i-2 in outside), default=281)
    regrasp = any(i > loss for i in a['held'])
    return dict(n=1, first_correct=first == key, first_wrong=first not in (key, 'none'),
                no_grasp=first == 'none', **{k: bool(v) for k, v in a.items()}, stable=r['stable'],
                alternative_hold=bool(b['held']), contact_loss=loss <= 280, regrasp=regrasp,
                regrasp_stable=regrasp and r['stable'], lift_unstable=bool(a['lift']) and not r['stable'],
                stable_without_carry=r['stable'] and not a['carry'], stable_without_hold=r['stable'] and not a['held'])


def read(path):
    return json.loads(path.read_bytes())


def report(stage):
    with (HERE.parent / 'codex-004/physical_v1.csv').open(encoding='utf-8') as f:
        table = {(r['source_task'], int(r['init_index']), r['cell']): r for r in csv.DictReader(f)}
    names = sorted({k[0] for k in table})
    groups = [(0, 0)] if stage == 'dev' else [(i, j) for i in range(3, 7) for j in range(10)]
    root = HERE / stage
    expected = {f'{m}-{i}-{j}.json' for m in MODELS for i, j in groups}
    assert {p.name for p in root.glob('*.json')} == expected
    paired, output = {}, {}
    for model in MODELS:
        total, replay, pairs = Counter(), Counter(), Counter()
        by_cell = {c: Counter() for c in CELLS}
        sources, devices = {}, set()
        for i, idx in groups:
            name = f'{model}-{i}-{idx}.json'
            rec = read(root / name)
            assert rec['gpu'].endswith('RTX 5090') and 1 <= rec['device'] <= 7
            devices.add(rec['device'])
            if model == 'oft':
                assert rec['policy']['norm'] in ('libero_object', 'libero_object_no_noops')
                assert rec['policy'] == read(HERE / 'dev/oft-0-0.json')['policy']
            else:
                prior = 'repeat5090' if stage == 'dev' else 'diagnostic' if idx < 2 else 'extension'
                previous = read(PREV / prior / name)
                assert previous['weight_sha256'] == rec['policy']['weight_sha256']
                old = {r['cell']: r for r in previous['rows']}
            assert tuple(r['cell'] for r in rec['rows']) == CELLS
            for r in rec['rows']:
                c = r['cell']
                guide = table[names[i], idx, c]
                assert guide['split'] == stage and guide['target'] == r['target']
                assert (r['model'], r['source_task'], r['init_index']) == (model, names[i], idx)
                assert r['seed'] == 60100 + 100*i + idx and 0 <= r['max_abs'] <= 1e-6
                assert r['block'] == (10 if model == 'smol' else 8)
                if model == 'intact':
                    assert r['task_key'] == 'libero_object/' + names[i]
                else:
                    assert r['prompt_tokens'] > 0
                fingerprint = r['handover_hash'], r['input_hashes'], r['seed']
                assert paired.setdefault((i, idx, c[:-1]), fingerprint) == fingerprint
                if model != 'oft':
                    for k in ('input_hashes', 'handover_hash', 'chunk_hash', 'actions_hash', 'first_grasp', 'stable'):
                        replay[k] += old[c][k] == r[k]
                metrics = decode(r)
                total.update(metrics)
                by_cell[c].update(metrics)
                sources.setdefault(guide['A'], Counter()).update(metrics)
            for a, b in zip(rec['rows'][::2], rec['rows'][1::2]):
                pairs.update(n=1, changed=a['chunk_hash'] != b['chunk_hash'],
                             both_correct=(a['first_grasp'], b['first_grasp']) == ('A', 'B'),
                             both_stable=a['stable'] and b['stable'])
        output[model] = dict(devices=sorted(devices), total=total, by_cell=by_cell, by_source=sources,
                             pairs=pairs, matches_006=replay)
        print(model, dict(total), dict(pairs), dict(replay))
    (HERE / f'{stage}.json').write_bytes((json.dumps(output, indent=2) + '\n').encode())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['dev', 'diagnostic'])
    report(parser.parse_args().stage)
