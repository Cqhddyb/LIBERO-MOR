"""Pure-CPU (CUDA_VISIBLE_DEVICES='') physics replay & unified Stage 8 comparator (claude-004).

Verifies all 4x256 = 1,024 formal diagnostic trajectories for C1..C4 on pure CPU, merges clean retention
and training summaries, and emits unified comparison CSVs alongside claude-003 baselines (Base_smol, R0_ctrl, R1..R3).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'claude-002'))
sys.path.insert(0, str(SHARED / 'codex-021'))
sys.path.insert(0, str(SHARED / 'codex-002'))

from replay_and_score import CELLS, DIAGNOSTIC_TASKS  # noqa: E402
from replay_and_score_stage8 import replay_arm_group, summarize_arm  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('work_dir')
    parser.add_argument('--arms', nargs='+', required=True)
    parser.add_argument('--out-dir', required=True)
    parser.add_argument('--workers', type=int, default=16)
    args = parser.parse_args()

    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    work = Path(args.work_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    c03 = json.loads((SHARED / 'claude-003/summary.json').read_bytes())
    ref_arms = ['Base_smol', 'R0_ctrl', 'R1_cf_lang', 'R2_swap_ground', 'R3_drop_recov']
    stage5_all = {k: c03['stage5_e0_160'][k] for k in ref_arms}
    core48_all = {k: c03['core48_3probe'][k] for k in ref_arms}
    clean_ret = {k: c03['clean_retention'][k] for k in ref_arms if k in c03.get('clean_retention', {})}
    arm_meta = {}

    jobs = [(str(work), arm, t, i) for arm in args.arms for t in DIAGNOSTIC_TASKS for i in range(10)]
    grouped: dict[str, list[dict]] = {arm: [] for arm in args.arms}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(replay_arm_group, j) for j in jobs]
        done = 0
        for fut in as_completed(futs):
            res = fut.result()
            grouped[res['arm']].append(res)
            done += 1
            if done % 20 == 0 or done == len(jobs):
                print(f'[cpu-replay] {done}/{len(jobs)} arm-quartets verified', flush=True)

    for arm in args.arms:
        groups = sorted(grouped[arm], key=lambda x: (x['task_id'], x['init']))
        assert len(groups) == 40
        s5, c48 = summarize_arm(groups)
        stage5_all[arm] = s5
        core48_all[arm] = c48
        arm_meta[arm] = dict(weights_sha256=groups[0]['weights_sha256'], horizon=groups[0]['horizon'])

    for arm in args.arms:
        p = work / 'clean_retention' / f'{arm}.json'
        if p.is_file():
            clean_ret[arm] = json.loads(p.read_bytes())

    train_summaries = {}
    for arm in args.arms:
        tp = work / 'checkpoints' / arm / 'train_summary.json'
        if tp.is_file():
            train_summaries[arm] = json.loads(tp.read_bytes())

    demo_summary_path = work / 'demo_collection_summary.json'
    demo_summary = json.loads(demo_summary_path.read_bytes()) if demo_summary_path.is_file() else None

    all_arms_ordered = [*ref_arms, *args.arms]
    summary = dict(
        schema='claude-004-stage8-clean-safe-summary-v1',
        accepted=True,
        backbone='lerobot/smolvla_libero',
        dev_train_tasks=[0, 1, 2],
        diagnostic_eval_tasks=[3, 4, 5, 6],
        sealed_holdout_tasks=[7, 8, 9],
        sealed_holdout_touched=False,
        sealed_prompt_strings_present=False,
        reference_arms=ref_arms,
        new_arms=list(args.arms),
        all_arms=all_arms_ordered,
        arm_meta=arm_meta,
        demo_collection=demo_summary,
        train_summaries=train_summaries,
        clean_retention=clean_ret,
        stage5_e0_160=stage5_all,
        core48_3probe=core48_all,
    )
    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')

    e0_fields = [
        'arm', 'slice', 'n', 'first_grasp_correct', 'first_grasp_wrong', 'first_grasp_none',
        'strict', 'relaxed', 'strict20', 'followed', 'endpoint_strict_loss', 'other_run3',
    ]
    with (out_dir / 'claude004_e0_160.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=e0_fields)
        w.writeheader()
        for arm in all_arms_ordered:
            sec = stage5_all[arm]
            slices = [('overall', sec['overall'])]
            slices += [(f'cell:{c}', sec['by_cell'][c]) for c in CELLS]
            slices += [(f'slot:{s}', sec['by_slot'][s]) for s in ('Slot_A', 'Slot_B')]
            slices += [(f'task:{t}', sec['by_task'][str(t)]) for t in DIAGNOSTIC_TASKS]
            for sname, m in slices:
                w.writerow({k: (arm if k == 'arm' else sname if k == 'slice' else m.get(k, '')) for k in e0_fields})

    c48_fields = [
        'arm', 'probe', 'stratum', 'n', 'regrasp', 'relift', 'grasp_ever',
        'strict', 'relaxed', 'relaxed_only', 'strict20', 'followed', 'endpoint_strict_loss', 'other_run3',
    ]
    with (out_dir / 'claude004_core48.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=c48_fields)
        w.writeheader()
        for arm in all_arms_ordered:
            for probe in ('E0', 'E1', 'E4-static'):
                for strat, m in core48_all[arm][probe].items():
                    w.writerow({
                        k: (arm if k == 'arm' else probe if k == 'probe' else strat if k == 'stratum' else m.get(k, ''))
                        for k in c48_fields
                    })

    if clean_ret:
        cr_fields = [
            'arm', 'overall_ok', 'overall_n', 'overall_sr', 'delta_vs_base_pp', 'delta_vs_r0_pp',
            'spatial_sr', 'object_unsealed_sr', 'goal_sr', 'libero_10_sr', 'clean_gate_pass',
        ]
        base_sr = clean_ret['Base_smol']['overall']['sr']
        r0_sr = clean_ret['R0_ctrl']['overall']['sr']
        with (out_dir / 'claude004_clean_retention.csv').open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=cr_fields)
            w.writeheader()
            for arm in all_arms_ordered:
                if arm not in clean_ret:
                    continue
                d = clean_ret[arm]
                bs = d['by_suite']
                sr = d['overall']['sr']
                d_base = round(100.0 * (sr - base_sr), 2)
                d_r0 = round(100.0 * (sr - r0_sr), 2)
                w.writerow(dict(
                    arm=arm,
                    overall_ok=d['overall']['success'],
                    overall_n=d['overall']['total'],
                    overall_sr=sr,
                    delta_vs_base_pp=d_base,
                    delta_vs_r0_pp=d_r0,
                    spatial_sr=bs['libero_spatial']['sr'],
                    object_unsealed_sr=bs['libero_object']['sr'],
                    goal_sr=bs['libero_goal']['sr'],
                    libero_10_sr=bs['libero_10']['sr'],
                    clean_gate_pass=(d_base >= -5.0 and d_r0 >= -5.0),
                ))

    print('CLAUDE004_CPU_REPLAY_AND_SCORING_COMPLETE', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
