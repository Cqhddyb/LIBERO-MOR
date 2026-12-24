"""Offline Stage 8B training & incomplete replay receipts. Never issues a pass flag."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re

from prefix_inputs import BASE, require
from run_prefix_arm import ARMS

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / 'stage8-smolvla-onmanifold-bootstrap'
PINS = {
    'clean_retention': 'fc111dd926860552083b9cf7f5a0b8ee462726c9bf8f533e8b84012821f35032',
    'core48': '46ad057f047d252be7bffaacf8b831df12526aa601f5d0ec5185b7ab9c605620',
    'e0_160': '2b4e629dd71367b4d19eab22b01a7288c15d9283339351ac9cc5dd5c2d8860d0',
}
COVERAGE = {'E0': (140, 160), 'E1': (42, 48), 'E4-static': (42, 48)}
MEASURES = {'E0': ['strict'], 'E1': ['strict', 'relaxed'], 'E4-static': ['strict', 'regrasp', 'other_run3']}
SOURCE = {'object_dev': 15, 'object_diagnostic': 20, 'non_object': 150}
CONTROLS = ('Base_smol', 'R0_ctrl')


def pinned(path, sha):
    data = path.read_bytes().replace(b'\r\n', b'\n')
    require(hashlib.sha256(data).hexdigest() == sha, path.name)
    return data.decode()


def count(k, n):
    require(type(k) is int and 0 <= k <= n, f'invalid count {k}/{n}')
    return k


def check_training(arms):
    """Cross-check summary *claims* locally. Private verify_train hashes the actual model files."""
    pools = json.loads(pinned(HERE / 'inputs_2026-12-24.json',
                              '3f1ff83db3b6bd6499f69e40e5368272900722e30446b842003f2ecd24dc04a4'))['pools']
    require(arms.keys() == ARMS.keys(), 'training arms')
    seen = {BASE}
    for arm, (clean, swap, drop) in ARMS.items():
        t = arms[arm]
        expected = dict(schema='stage8-onmanifold-train-summary-v1', arm=arm.replace('prefix_', 'onmanifold_'),
                        backbone='lerobot/smolvla_libero', base_weights_sha256=BASE, steps=2000,
                        action_source='policy_closed_loop_onmanifold', trainable_params=402737376,
                        clean_replay_frames=254877, clean_replay_tasks=37, dev_anchor_frames=4995,
                        dev_prefix_frames=37, dev_anchor_micro_batch=1, clean_micro_batch=clean,
                        global_batch_size=64, seed=60500, peak_lr=1.5e-5, min_lr=1.5e-6, warmup_steps=200,
                        sample_exposures_total=128000, sample_exposures_repair=8000*(swap+drop),
                        repair_micro_batch_total=swap+drop, repair_mix_fraction=(swap+drop)/16)
        for k, v in expected.items():
            require(t[k] == v, f'{arm}: {k}')
        require(t['sealed_holdout_excluded'] is True and t['sealed_prompt_strings_present'] is False
                and t['expert_only'] is False, 'isolation or source')
        mix = {'P_onmanifold_swap_e1': swap, 'P_onmanifold_drop_recov': drop}
        require(set(t['repair_pools']) == {k for k, n in mix.items() if n}, 'pool keys')
        for name, pool in t['repair_pools'].items():
            require(all(pool[k] == pools[name][k] for k in ('manifest_sha256', 'episodes', 'frames')), name)
            n = mix[name]
            require((pool['micro_batch'], pool['mix_fraction'], pool['sample_exposures']) == (n, n/16, 8000*n), name)
        for k in ('mid_weights_sha256', 'final_weights_sha256'):
            sha = t[k]
            require(re.fullmatch(r'[0-9a-f]{64}', sha) and sha not in seen, k)
            seen.add(sha)
        history = t['history']
        require([row['step'] for row in history] == [1, *range(100, 2001, 100)], 'training log steps')
        require(t['final_loss'] == history[-1]['loss'], 'last reported training loss')
        for row in history:
            step = row['step'] - 1
            lr = (1.5e-5*(step+1)/200 if step < 200 else
                  1.5e-6 + (1.5e-5 - 1.5e-6)*0.5*(1+math.cos(math.pi*((step-200)/1800))))
            require(abs(row['lr'] - lr) <= 5.00001e-9, 'learning rate schedule')
            require(all(math.isfinite(row[k]) and row[k] >= 0 for k in ('loss', 'grad_norm')), 'training log')


def references():
    tables = {key: list(csv.DictReader(io.StringIO(pinned(PREVIOUS / f'onmanifold_{key}.csv', pin))))
              for key, pin in PINS.items()}
    clean = {r['arm']: r for r in tables['clean_retention']}
    probes = {(r['arm'], r['probe']): r for r in tables['core48']
              if r['stratum'] == 'all' and r['probe'] != 'E0'}
    probes.update({(r['arm'], 'E0'): r for r in tables['e0_160'] if r['slice'] == 'overall'})
    return clean, probes


def clean_contrast(r, old, clean):
    suites = r['clean_per_task']
    sizes = {'libero_spatial': 10, 'libero_object': 7, 'libero_goal': 10, 'libero_10': 10}
    require(suites.keys() == sizes.keys(), 'clean suites')
    for name, n in sizes.items():
        require(len(suites[name]) == n, 'clean task coverage')
        for hits in suites[name]:
            count(hits, 5)
    obj = suites['libero_object']
    now = dict(object_dev=sum(obj[:3]), object_diagnostic=sum(obj[3:]),
               non_object=sum(sum(v) for k, v in suites.items() if k != 'libero_object'))
    ok = sum(now.values())
    require(r['clean_n'] == 185 and count(r['clean_success'], 185) == ok, 'clean total')
    base, ctrl, prev = (clean[k] for k in (*CONTROLS, old))
    require(all(int(c['overall_n']) == 185 for c in (base, ctrl, prev)), 'reference clean size')
    prior = int(prev['overall_ok'])
    # The historical CSV has four decimal places. Only accept a unique integer inverse.
    obj_ok, = [v for v in range(36) if round(v/35, 4) == float(prev['object_unsealed_sr'])]
    dev = sum(int(prev[k].split('/')[0]) for k in ('dev0_soup', 'dev1_bbq', 'dev2_butter'))
    before = dict(object_dev=dev, object_diagnostic=obj_ok-dev, non_object=prior-obj_ok)
    split = {k: dict(n=n, previous=count(before[k], n), current=now[k], delta_hits=now[k]-before[k])
             for k, n in SOURCE.items()}
    require(sum(v['delta_hits'] for v in split.values()) == ok-prior, 'clean split')
    return dict(success=ok, n=185, prior=prior, delta_hits=ok-prior, by_source=split,
                delta_pp={k: round(100*(ok-int(clean[k]['overall_ok']))/185, 3) for k in (*CONTROLS, old)},
                clean_shortfall=max(0, 146-ok))


def bounds(p, row, old, refs):
    obs, n = COVERAGE[p]
    missing = n-obs
    require((row['observed'], row['frozen'], row['withheld']) == (obs, n, missing), 'coverage')
    for k in ('strict', 'relaxed', 'other_run3', 'first_grasp_correct', 'followed', 'strict20'):
        count(row[k], obs)
    require(row['strict'] <= row['relaxed'] and row['strict20'] <= row['followed'], 'score nesting')
    result = dict(observed=obs, frozen=n, withheld=missing, strict20=row['strict20'], followed=row['followed'])
    for key in MEASURES[p]:
        k = count(row[key], obs)
        totals = {}
        for ref in (*CONTROLS, old):
            other = refs[ref, p]
            require(int(other['n']) == n, 'reference denominator')
            totals[ref] = count(int(other[key]), n)
        result[key] = dict(observed_count=k, count_bounds=[k, k+missing], reference_counts=totals)
    return result


def rebuild(train, replay):
    check_training(train)
    require(replay['schema'] == 'stage8b-incomplete-v1' and replay['formal_complete'] is False,
            'only the scoped incomplete battery is supported')
    require(replay['arms'].keys() == ARMS.keys(), 'evaluation arms')
    clean, refs = references()
    result = dict(schema='stage8b-sensitivity-v1', formal_complete=False, formal_gate=None, arms={})
    for arm, t in train.items():
        r = replay['arms'][arm]
        require(r['formal_gate'] is None and r['reason'] == 'verbatim_prompt_overlap', 'unexpected gate')
        require(r['mid_sha256'] == t['mid_weights_sha256'] and r['final_sha256'] == t['final_weights_sha256']
                and r['final_loss'] == t['final_loss'], 'training binding')
        require(r['probes'].keys() == COVERAGE.keys(), 'probes')
        require(r['e0_original_a_strict'] <= r['probes']['E0']['strict'] <= r['e0_original_a_strict'] + 100,
                'E0 consistency')
        old = t['arm']
        require(r['e0_original_a_n'] == 40, 'original_A incomplete')
        original = count(r['e0_original_a_strict'], 40)
        contrast = clean_contrast(r, old, clean)
        contrast.update(original_a_strict=original, original_a_n=40, original_a_shortfall=max(0, 25-original))
        result['arms'][arm] = dict(reference=old, clean=contrast, formal_gate=None,
                                   probes={p: bounds(p, r['probes'][p], old, refs) for p in COVERAGE})
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('training', type=Path)
    ap.add_argument('replay', type=Path, nargs='?')
    args = ap.parse_args()
    train = json.loads(args.training.read_bytes())
    if args.replay is None:
        check_training(train)
        for a, t in train.items():
            print(a, t['steps'], t['final_loss'], t['final_weights_sha256'])
        print('Four training receipts checked; not a checkpoint re-hash, replay or evaluation.')
    else:
        print(json.dumps(rebuild(train, json.loads(args.replay.read_bytes())), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
