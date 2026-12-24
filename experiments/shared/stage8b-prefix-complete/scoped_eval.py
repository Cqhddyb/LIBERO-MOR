"""Stage 8B: scoped subset only. No inference on overlapping prompts; no pass flag."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import lru_cache
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace

from prefix_inputs import BASE, digest, require
from run_prefix_arm import ARMS

SHARED = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SHARED / d) for d in ('claude-003', 'claude-004')]
from train_stage8_smolvla import SEALED_TASK_STRINGS

TASKS = dict(enumerate(('chocolate_pudding', 'cream_cheese', 'ketchup', 'milk'), 3))
CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
FULL = {'E0': 160, 'E1': 48, 'E4-static': 48}
PARTIAL = {'E0': 140, 'E1': 42, 'E4-static': 42}


def allowed_cells(task, init):
    require(task in TASKS and 0 <= init < 10, 'diagnostic scope')
    return CELLS[::2] if task == 3 else CELLS


def selected_csv(path, *, layouts):
    # Read just a header and the diagnostic byte ranges, not the reserved tail.
    # Pinned offsets refer to LF; support the original CRLF layout file too.
    with path.open('rb', buffering=0) as f:
        head = f.readline(320)
        cr = int(head.endswith(b'\r\n'))
        if layouts:
            require(path.stat().st_size == 76045 + 201 * cr, 'unexpected layout file')
            f.seek(22763 + 61 * cr)
            data = head + f.read(30200 + 80 * cr)
            pin = 'a9b13e10f4443fc0a7b5dc5a749aba00a83560e360df59516b6d1a189ea57d93'
        else:
            require(path.stat().st_size == 148685 + 401 * cr, 'unexpected physical file')
            f.seek(44765 + 121 * cr)
            data = head
            for _ in range(10):
                for keep, skip in ((407, 392), (408, 393)):
                    data += f.read(keep + cr)
                    f.seek(skip + cr, os.SEEK_CUR)
            data += f.read(104645 + 281 * cr - f.tell())
            pin = '8103396eb532250a222f837e3f2dbbce50edcb84cde8a47b9dc8aa82a66737ac'
    data = data.replace(b'\r\n', b'\n')
    require(hashlib.sha256(data).hexdigest() == pin, 'selected CSV pin')
    return list(csv.DictReader(io.StringIO(data.decode())))


@lru_cache(maxsize=1)
def tables(base):
    rows = selected_csv(base / 'physical_v1.csv', layouts=False)
    refs = selected_csv(base.parent / 'codex-003/wait_layouts.csv', layouts=True)
    table = {(r['source_task'], int(r['init_index']), r['cell']): r for r in rows}
    by_layout = {(r['task'], int(r['index']), r['layout']): r for r in refs}
    require(len(rows) == len(table) == 140 and len(refs) == len(by_layout) == 80, 'table coverage')
    for r in rows:
        require(r['split'] == 'diagnostic' and r['physics'] == 'witnessed', 'non-diagnostic row')
        require(r['instruction'].strip().lower() not in SEALED_TASK_STRINGS, 'blocked instruction')
    return table, by_layout


def scope(base, task, init):
    cells = allowed_cells(task, init)
    table, refs = tables(base)
    name = f'pick_up_the_{TASKS[task]}_and_place_it_in_the_basket'
    rows = {c: table[name, init, c] for c in cells}
    return name, rows, cells, refs


def verify_train(work, arm):
    ck = work / 'checkpoints' / arm
    d = json.loads((ck / 'train_summary.json').read_bytes())
    clean, swap, drop = ARMS[arm]
    expected = dict(arm=arm.replace('prefix_', 'onmanifold_'), base_weights_sha256=BASE,
                    steps=2000, global_batch_size=64, seed=60500, warmup_steps=200,
                    peak_lr=1.5e-5, min_lr=1.5e-6, trainable_params=402737376,
                    clean_micro_batch=clean, clean_replay_tasks=37, clean_replay_frames=254877,
                    dev_prefix_frames=37, dev_anchor_frames=4995, dev_anchor_micro_batch=1,
                    sealed_holdout_excluded=True, sealed_prompt_strings_present=False)
    require(all(d[k] == v for k, v in expected.items()), 'training settings drift')
    require([x['step'] for x in d['history']] == [1, *range(100, 2001, 100)], 'step coverage')
    require(all(math.isfinite(x[k]) for x in d['history'] for k in ('loss', 'grad_norm')), 'nonfinite training')
    pins = json.loads(Path(__file__).with_name('inputs_2026-12-24.json').read_bytes())['pools']
    counts = {'P_onmanifold_swap_e1': swap, 'P_onmanifold_drop_recov': drop}
    require({n: v['micro_batch'] for n, v in d['repair_pools'].items()} ==
            {n: v for n, v in counts.items() if v}, 'training allocation')
    for key, v in d['repair_pools'].items():
        require(all(v[k] == pins[key][k] for k in ('manifest_sha256', 'frames', 'episodes')), 'pool drift')
    for step, field in [('final', 'final_weights_sha256'), ('step_1000', 'mid_weights_sha256')]:
        require(digest(ck / step / 'model.safetensors') == d[field], field)
    return d


def shard(part):
    require(part is None or part in range(4), 'invalid partition')
    return [f'{t}:{i}' for t in TASKS for i in range(10)
            if part is None or ((t - 3) * 10 + i) % 4 == part]


def run(work, arm, mode, part):
    import eval_stage8_smolvla as ev
    if mode == 'precheck':
        n = Counter()
        for t in TASKS:
            for i in range(10):
                _, _, specs = ev.load_diag_group(work, t, i, scope=scope)
                for key in (ev.CORE_PROBES if i < 3 else ev.EXT_PROBES):
                    n[key] += len(specs)
        require(n == PARTIAL, 'diagnostic coverage')
        print('Scoped inputs checked (no model calls):', n)
        return 0
    verify_train(work, arm)
    args = SimpleNamespace(arm=arm, work_dir=work, checkpoint=work / 'checkpoints' / arm / 'final',
                           groups=shard(part), horizon=10, clean_seeds=5, clean_out=work / 'clean_retention' / f'{arm}.json')
    if mode == 'diagnostic':
        return ev.run_diagnostic_mode(args, scope=scope)
    from eval_stage8_clean_safe import run_clean_retention_detailed
    ev.verify_host_gates(work, os.environ['CUDA_VISIBLE_DEVICES'])
    require(not args.clean_out.exists(), 'existing clean results')
    return run_clean_retention_detailed(args)


def replay(job):
    require(os.environ['CUDA_VISIBLE_DEVICES'] == '', 'CPU replay')
    from replay_and_score_stage8 import replay_arm_group
    return replay_arm_group(job, scope=scope)


def summarize(groups, arm, sha):
    expected = {(t, i, c, probe) for t in TASKS for i in range(10) for c in allowed_cells(t, i)
                for probe in (FULL if i < 3 else ['E0'])}
    rows = {}
    for group in groups:
        require(group['arm'] == arm and group['weights_sha256'] == sha and group['horizon'] == 10, 'binding')
        for cell in group['cells']:
            for p, trajectory in cell['arms'].items():
                key = group['task_id'], group['init'], cell['cell'], p
                require(key not in rows, 'duplicate physical condition')
                rows[key] = trajectory['score']
    require(set(rows) == expected and len(rows) == 224, 'incomplete safe slice')
    report = {}
    for p, total in FULL.items():
        scores = [v for k, v in rows.items() if k[-1] == p]
        require(len(scores) == PARTIAL[p], p)
        fields = ['strict', 'relaxed', 'other_run3', 'followed', 'strict20', 'first_grasp_correct']
        if p == 'E4-static':
            fields.append('regrasp')
        counts = {k: sum(s[k] is True for s in scores) for k in fields}
        report[p] = dict(observed=len(scores), frozen=total, withheld=total-len(scores), **counts)
    original = [v['strict'] for k, v in rows.items() if k[2:] == ('original_A', 'E0')]
    require(len(original) == 40, 'original_A coverage')
    return dict(probes=report, e0_original_a_strict=sum(original), e0_original_a_n=40,
                formal_gate=None, reason='verbatim_prompt_overlap')


def audit(work):
    require(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'disable GPU before launching replay')
    jobs = [(str(work), arm, t, i) for arm in ARMS for t in TASKS for i in range(10)]
    groups = {arm: [] for arm in ARMS}
    with ProcessPoolExecutor(max_workers=16) as pool:
        for j, group in enumerate(pool.map(replay, jobs), 1):
            groups[group['arm']].append(group)
            if j % 10 == 0:
                print('Replayed groups', j, '/', len(jobs), flush=True)
    report = dict(schema='stage8b-incomplete-v1', formal_complete=False, arms={})
    for arm in ARMS:
        train = verify_train(work, arm)
        sha = train['final_weights_sha256']
        res = summarize(groups[arm], arm, sha)
        clean = json.loads((work / 'clean_retention' / f'{arm}.json').read_bytes())
        require(clean['weights_sha256'] == sha and clean['arm'] == arm and clean['horizon'] == 10 and
                clean['sealed_holdout_touched'] is False and clean['seeds_per_task'] == 5, 'clean binding')
        counts = {}
        for suite in ('libero_spatial', 'libero_object', 'libero_goal', 'libero_10'):
            tasks = list(clean['by_task'][suite].values())
            require(sorted(x['task_id'] for x in tasks) == list(range(7 if suite == 'libero_object' else 10)), suite)
            require(all(x['total'] == 5 and 0 <= x['success'] <= 5 for x in tasks), 'clean per task')
            counts[suite] = [x['success'] for x in sorted(tasks, key=lambda x: x['task_id'])]
        hits = sum(map(sum, counts.values()))
        require(clean['overall']['success'] == hits and clean['overall']['total'] == 185, 'clean total')
        res.update(clean_success=hits, clean_n=185, clean_per_task=counts, final_sha256=sha,
                   mid_sha256=train['mid_weights_sha256'], final_loss=train['final_loss'])
        report['arms'][arm] = res
    with (work / 'partial_replay.json').open('x') as f:
        json.dump(report, f, sort_keys=True, indent=2)
        f.write('\n')


def main():
    require(__debug__, 'do not disable assertions')
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=('precheck', 'diagnostic', 'clean', 'audit'))
    p.add_argument('work', type=Path)
    p.add_argument('--arm', choices=ARMS)
    p.add_argument('--part', type=int, choices=range(4))
    args = p.parse_args()
    require(args.part is None or args.mode == 'diagnostic', 'only diagnostic partitions')
    if args.mode == 'audit':
        return audit(args.work.resolve())
    require(args.mode == 'precheck' or args.arm in ARMS, 'arm required')
    return run(args.work.resolve(), args.arm, args.mode, args.part)


if __name__ == '__main__':
    raise SystemExit(main())
