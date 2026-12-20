"""Pure-CPU (CUDA_VISIBLE_DEVICES='') physics replay & 13-arm unified Stage 8 comparator + pass-gate audit.

Verifies all 4x256 = 1,024 unseen diagnostic trajectories on pure CPU, merges all 9 prior Stage 8
reference arms (Base_smol, R0_ctrl, R1..R3, C1..C4) with the 4 new on-manifold policy-bootstrapped
arms, evaluates the preregistered dual Stage 8 -> Stage 9 pass gates, and emits compact public CSVs/JSON.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import json
import os
from pathlib import Path
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'claude-002'))
sys.path.insert(0, str(SHARED / 'codex-021'))
sys.path.insert(0, str(SHARED / 'codex-002'))

from replay_and_score import CELLS, DIAGNOSTIC_TASKS  # noqa: E402
from replay_and_score_stage8 import replay_arm_group, summarize_arm  # noqa: E402

DEV_OBJECT_TASK_NAMES = (
    'pick_up_the_alphabet_soup_and_place_it_in_the_basket',
    'pick_up_the_bbq_sauce_and_place_it_in_the_basket',
    'pick_up_the_butter_and_place_it_in_the_basket',
)


def evaluate_stage8_pass_gates(
    arm: str,
    clean_doc: dict[str, Any],
    base_clean_sr: float,
    r0_clean_sr: float,
    s5_doc: dict[str, Any],
    c48_doc: dict[str, Any],
    base_c48: dict[str, Any],
    r0_c48: dict[str, Any],
    base_s5: dict[str, Any],
    r0_s5: dict[str, Any],
) -> dict[str, Any]:
    """Audit preregistered dual pass gates: clean retention >= -5.0 pp AND positive cross-task net gain."""
    sr = float(clean_doc['overall']['sr'])
    d_base_pp = round(100.0 * (sr - base_clean_sr), 2)
    d_r0_pp = round(100.0 * (sr - r0_clean_sr), 2)
    clean_gate_pass = bool(d_base_pp >= -5.0 and d_r0_pp >= -5.0)

    e0_orig_a = int(s5_doc['by_cell']['original_A']['strict'])
    e0_slot_b_fg = int(s5_doc['by_slot']['Slot_B']['first_grasp_correct'])
    e0_overall_strict = int(s5_doc['overall']['strict'])

    e1_strict = int(c48_doc['E1']['all']['strict'])
    e1_relaxed = int(c48_doc['E1']['all']['relaxed'])
    e4_regrasp = int(c48_doc['E4-static']['all']['regrasp'])
    e4_strict = int(c48_doc['E4-static']['all']['strict'])
    e4_other3 = int(c48_doc['E4-static']['all']['other_run3'])

    base_e1_s = max(int(base_c48['E1']['all']['strict']), int(r0_c48['E1']['all']['strict']))
    base_e1_r = max(int(base_c48['E1']['all']['relaxed']), int(r0_c48['E1']['all']['relaxed']))
    base_e4_rg = max(int(base_c48['E4-static']['all']['regrasp']), int(r0_c48['E4-static']['all']['regrasp']))
    base_e4_s = max(int(base_c48['E4-static']['all']['strict']), int(r0_c48['E4-static']['all']['strict']))
    base_e4_o3 = min(int(base_c48['E4-static']['all']['other_run3']), int(r0_c48['E4-static']['all']['other_run3']))
    base_slot_b = max(int(base_s5['by_slot']['Slot_B']['first_grasp_correct']), int(r0_s5['by_slot']['Slot_B']['first_grasp_correct']))

    e0_no_collapse = bool(e0_orig_a >= 25)
    drop_net_gain = bool(e4_strict > base_e4_s and e4_regrasp > base_e4_rg and e4_other3 < base_e4_o3)
    swap_e1_net_gain = bool((e1_strict > base_e1_s or e1_relaxed > base_e1_r) or (e0_slot_b_fg > base_slot_b))
    joint_net_gain = bool((e1_strict > base_e1_s or e1_relaxed > base_e1_r) and e4_strict > base_e4_s and e4_other3 < base_e4_o3)

    if 'joint' in arm:
        target_repair_gain = joint_net_gain or (drop_net_gain and e1_strict >= base_e1_s)
    elif 'drop' in arm:
        target_repair_gain = drop_net_gain
    elif 'swap' in arm:
        target_repair_gain = swap_e1_net_gain
    else:
        target_repair_gain = drop_net_gain or swap_e1_net_gain

    return dict(
        arm=arm,
        clean_sr=sr,
        delta_vs_base_pp=d_base_pp,
        delta_vs_r0_pp=d_r0_pp,
        clean_gate_pass=clean_gate_pass,
        e0_original_a_strict=e0_orig_a,
        e0_overall_strict=e0_overall_strict,
        e0_no_collapse=e0_no_collapse,
        e0_slot_b_first_grasp=e0_slot_b_fg,
        e1_strict=e1_strict,
        e1_relaxed=e1_relaxed,
        e4_regrasp=e4_regrasp,
        e4_strict=e4_strict,
        e4_other_run3=e4_other3,
        drop_net_gain=drop_net_gain,
        swap_e1_net_gain=swap_e1_net_gain,
        joint_net_gain=joint_net_gain,
        target_repair_gain_pass=target_repair_gain,
        dual_stage9_gate_pass=bool(clean_gate_pass and e0_no_collapse and target_repair_gain),
    )


def _extract_dev_object_scores(clean_doc: dict[str, Any]) -> tuple[str, str, str]:
    obj_tasks = clean_doc.get('by_task', {}).get('libero_object', {})
    vals = []
    for tname in DEV_OBJECT_TASK_NAMES:
        if tname in obj_tasks:
            t = obj_tasks[tname]
            vals.append(f'{t["success"]}/{t["total"]}')
        else:
            vals.append('')
    return vals[0], vals[1], vals[2]


def main() -> int:
    parser = argparse.ArgumentParser(description='Pure-CPU replay & 13-arm Stage 8 on-manifold scorer.')
    parser.add_argument('work_dir')
    parser.add_argument('--arms', nargs='+', required=True)
    parser.add_argument('--out-dir', required=True)
    parser.add_argument('--workers', type=int, default=16)
    args = parser.parse_args()

    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    work = Path(args.work_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    c04 = json.loads((SHARED / 'claude-004/summary.json').read_bytes())
    ref_arms = list(c04['all_arms'])
    stage5_all = {k: c04['stage5_e0_160'][k] for k in ref_arms}
    core48_all = {k: c04['core48_3probe'][k] for k in ref_arms}
    clean_ret = {k: c04['clean_retention'][k] for k in ref_arms if k in c04.get('clean_retention', {})}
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

    demo_summary_path = work / 'bootstrap_collection_summary.json'
    demo_summary = json.loads(demo_summary_path.read_bytes()) if demo_summary_path.is_file() else None

    all_arms_ordered = [*ref_arms, *args.arms]
    base_sr = float(clean_ret['Base_smol']['overall']['sr'])
    r0_sr = float(clean_ret['R0_ctrl']['overall']['sr'])
    pass_gate_audit = {}
    for arm in all_arms_ordered:
        if arm in clean_ret:
            pass_gate_audit[arm] = evaluate_stage8_pass_gates(
                arm=arm,
                clean_doc=clean_ret[arm],
                base_clean_sr=base_sr,
                r0_clean_sr=r0_sr,
                s5_doc=stage5_all[arm],
                c48_doc=core48_all[arm],
                base_c48=core48_all['Base_smol'],
                r0_c48=core48_all['R0_ctrl'],
                base_s5=stage5_all['Base_smol'],
                r0_s5=stage5_all['R0_ctrl'],
            )

    summary = dict(
        schema='stage8-smolvla-onmanifold-bootstrap-summary-v1',
        accepted=True,
        experiment_id='stage8-smolvla-onmanifold-bootstrap',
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
        bootstrap_collection=demo_summary,
        train_summaries=train_summaries,
        pass_gate_audit=pass_gate_audit,
        clean_retention=clean_ret,
        stage5_e0_160=stage5_all,
        core48_3probe=core48_all,
    )
    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')

    e0_fields = [
        'arm', 'slice', 'n', 'first_grasp_correct', 'first_grasp_wrong', 'first_grasp_none',
        'strict', 'relaxed', 'strict20', 'followed', 'endpoint_strict_loss', 'other_run3',
    ]
    with (out_dir / 'onmanifold_e0_160.csv').open('w', encoding='utf-8', newline='') as f:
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
    with (out_dir / 'onmanifold_core48.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=c48_fields)
        w.writeheader()
        for arm in all_arms_ordered:
            for probe in ('E0', 'E1', 'E4-static'):
                for strat, m in core48_all[arm][probe].items():
                    w.writerow({
                        k: (arm if k == 'arm' else probe if k == 'probe' else strat if k == 'stratum' else m.get(k, ''))
                        for k in c48_fields
                    })

    cr_fields = [
        'arm', 'overall_ok', 'overall_n', 'overall_sr', 'delta_vs_base_pp', 'delta_vs_r0_pp',
        'spatial_sr', 'object_unsealed_sr', 'goal_sr', 'libero_10_sr',
        'dev0_soup', 'dev1_bbq', 'dev2_butter', 'clean_gate_pass', 'dual_stage9_gate_pass',
    ]
    with (out_dir / 'onmanifold_clean_retention.csv').open('w', encoding='utf-8', newline='') as f:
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
            soup_s, bbq_s, butter_s = _extract_dev_object_scores(d)
            audit_row = pass_gate_audit.get(arm, {})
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
                dev0_soup=soup_s,
                dev1_bbq=bbq_s,
                dev2_butter=butter_s,
                clean_gate_pass=audit_row.get('clean_gate_pass', False),
                dual_stage9_gate_pass=audit_row.get('dual_stage9_gate_pass', False),
            ))

    print('STAGE8_ONMANIFOLD_CPU_REPLAY_AND_SCORING_COMPLETE', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
