"""Pure-CPU (CUDA_VISIBLE_DEVICES='') frame-by-frame physics replay & Stage 8 multi-arm scorer (claude-003)."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SHARED / 'codex-021'))
sys.path.insert(0, str(SHARED / 'codex-002'))
sys.path.insert(0, str(SHARED / 'claude-002'))

from replay_and_score import (  # noqa: E402
    CELLS,
    CORE_PROBES,
    DIAGNOSTIC_TASKS,
    EXT_PROBES,
    cpu_replay_trace,
    summarize_core48,
    summarize_e0_160,
)
from scoring import score_quartet  # noqa: E402


def replay_arm_group(args_tuple, *, scope=None):
    work_str, arm, task_id, init_idx = args_tuple
    if arm.startswith('prefix_') and scope is None:
        raise ValueError('Stage 8B requires scoped replay')
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    work = Path(work_str)
    sys.path.insert(0, str(SHARED / 'codex-010'))
    from handoff import Observer, ev, oracle
    from eval_stage8_smolvla import load_diag_group

    stem = f'{arm}-{task_id}-{init_idx}'
    raw_dir = work / arm / 'raw'
    doc = json.loads((raw_dir / f'{stem}.raw.json').read_bytes())
    assert doc['arm'] == arm and doc['task_id'] == task_id and doc['init'] == init_idx
    task_name, seed, cell_specs = load_diag_group(work, task_id, init_idx, scope=scope)
    assert doc['source_task'] == task_name and doc['seed'] == seed

    probes = CORE_PROBES if init_idx <= 2 else EXT_PROBES
    env = oracle.make_env(task_name)
    public_cells = []
    try:
        with np.load(raw_dir / f'{stem}.npz', allow_pickle=False) as arc:
            assert set(doc['cells']) == set(cell_specs)
            if scope is not None:
                assert doc['schema'] == 'stage8b-scoped-raw-v1'
                assert set(arc.files) == {f'{c}__{p}' for c in cell_specs for p in probes}
            for cell in cell_specs:
                _, _, _, o7, o11, _ = cell_specs[cell]
                c_doc = doc['cells'][cell]
                arm_res = {}
                for probe_name, (cut, length) in probes.items():
                    r = c_doc['arms'][probe_name]
                    actions = arc[f'{cell}__{probe_name}']
                    assert actions.shape == (length, 7) and actions.dtype == np.float32
                    assert np.isfinite(actions).all() and np.abs(actions).max() <= 1.0
                    assert ev.digest(actions) == r['actions']
                    assert ev.digest(actions[:doc['horizon']]) == r['first_chunk_sent']
                    assert r['first_action'] == actions[0].tolist()

                    rep = cpu_replay_trace(env, cell_specs[cell], cut, actions, ev, Observer, oracle)
                    assert rep['states'] == r['states'], (arm, stem, cell, probe_name, 'states')
                    assert rep['runs'] == r['events'], (arm, stem, cell, probe_name, 'events')
                    assert rep['masks'] == r['contacts'], (arm, stem, cell, probe_name, 'contacts')
                    assert rep['source_done'] == r['source_done'], (arm, stem, cell, probe_name, 'done')
                    assert rep['checkpoints'] == r['checkpoints'], (arm, stem, cell, probe_name, 'ckpts')
                    assert rep['first_grasp'] == r['first_grasp'] and rep['grasp_t'] == r['grasp_t'], (
                        arm, stem, cell, probe_name, rep['first_grasp'], r['first_grasp']
                    )
                    expected_inputs = (
                        o11['checkpoints'][str(cut)]['inputs']
                        if (cut > 0 and o11 is not None)
                        else o7['input_hashes']
                    )
                    assert r['inputs'] == expected_inputs and 0.0 <= r['max_abs'] <= 1e-6
                    if probe_name == 'E4-static':
                        assert rep['confirmed'] is True

                    arm_res[probe_name] = dict(
                        cut=cut,
                        steps=length,
                        horizon=doc['horizon'],
                        initial=r['initial'],
                        max_abs=r['max_abs'],
                        inputs=r['inputs'],
                        checkpoints=r['checkpoints'],
                        oracle_reference=r['oracle_reference'],
                        confirmed=rep['confirmed'],
                        first_chunk_sent=r['first_chunk_sent'],
                        actions=r['actions'],
                        states=rep['states'],
                        events_sha256=rep['events_sha256'],
                        verified_steps=rep['verified_steps'],
                        source_done=rep['source_done'],
                        first_grasp=rep['first_grasp'],
                        grasp_t=rep['grasp_t'],
                        score=rep['score'],
                    )
                public_cells.append(dict(
                    cell=cell,
                    slot=c_doc['slot'],
                    target=c_doc['target'],
                    A=c_doc['A'],
                    B=c_doc['B'],
                    arms=arm_res,
                ))
    finally:
        env.close()

    q_e0 = None
    if len(public_cells) == len(CELLS):
        for a_cell, b_cell in ((public_cells[0], public_cells[1]), (public_cells[2], public_cells[3])):
            for key in ('initial', 'inputs'):
                assert a_cell['arms']['E0'][key] == b_cell['arms']['E0'][key]
        q_e0 = score_quartet({c['cell']: c['arms']['E0']['first_grasp'] for c in public_cells})
    else:
        assert scope is not None and task_id == 3
        assert [c['cell'] for c in public_cells] == ['original_A', 'swapped_A']
    return dict(
        arm=arm,
        task_id=task_id,
        init=init_idx,
        seed=seed,
        source_task=task_name,
        weights_sha256=doc['weights_sha256'],
        horizon=doc['horizon'],
        quartet_e0=q_e0,
        cells=public_cells,
    )


def summarize_arm(groups: list[dict]) -> tuple[dict, dict]:
    stage5 = summarize_e0_160(groups)
    core48 = summarize_core48([g for g in groups if g['init'] <= 2])
    return stage5, core48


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

    c01 = json.loads((SHARED / 'claude-001/summary.json').read_bytes())
    stage5_all = {'Base_smol': c01['stage5_e0_160']['smol']}
    core48_all = {'Base_smol': c01['core48_3probe']['smol']}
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

    clean_ret = {}
    for name in ['Base_smol', *args.arms]:
        p = work / 'clean_retention' / f'{name}.json'
        if p.is_file():
            clean_ret[name] = json.loads(p.read_bytes())

    train_summaries = {}
    for arm in args.arms:
        tp = work / 'checkpoints' / arm / 'train_summary.json'
        if tp.is_file():
            train_summaries[arm] = json.loads(tp.read_bytes())

    demo_summary_path = work / 'demo_collection_summary.json'
    demo_summary = json.loads(demo_summary_path.read_bytes()) if demo_summary_path.is_file() else None

    summary = dict(
        schema='claude-003-stage8-summary-v1',
        accepted=True,
        backbone='lerobot/smolvla_libero',
        dev_train_tasks=[0, 1, 2],
        diagnostic_eval_tasks=[3, 4, 5, 6],
        sealed_holdout_tasks=[7, 8, 9],
        sealed_holdout_touched=False,
        arms=['Base_smol', *args.arms],
        arm_meta=arm_meta,
        demo_collection=demo_summary,
        train_summaries=train_summaries,
        clean_retention=clean_ret,
        stage5_e0_160=stage5_all,
        core48_3probe=core48_all,
    )
    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')

    # Write compact CSV tables
    e0_fields = [
        'arm', 'slice', 'n', 'first_grasp_correct', 'first_grasp_wrong', 'first_grasp_none',
        'strict', 'relaxed', 'strict20', 'followed', 'endpoint_strict_loss', 'other_run3',
    ]
    with (out_dir / 'stage8_e0_160.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=e0_fields)
        w.writeheader()
        for arm in ['Base_smol', *args.arms]:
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
    with (out_dir / 'stage8_core48.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=c48_fields)
        w.writeheader()
        for arm in ['Base_smol', *args.arms]:
            for probe in ('E0', 'E1', 'E4-static'):
                for strat, m in core48_all[arm][probe].items():
                    w.writerow({
                        k: (arm if k == 'arm' else probe if k == 'probe' else strat if k == 'stratum' else m.get(k, ''))
                        for k in c48_fields
                    })

    if clean_ret:
        cr_fields = ['arm', 'overall_ok', 'overall_n', 'overall_sr', 'spatial_sr', 'object_unsealed_sr', 'goal_sr', 'libero_10_sr']
        with (out_dir / 'stage8_clean_retention.csv').open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=cr_fields)
            w.writeheader()
            for arm, d in clean_ret.items():
                bs = d['by_suite']
                w.writerow(dict(
                    arm=arm,
                    overall_ok=d['overall']['success'],
                    overall_n=d['overall']['total'],
                    overall_sr=d['overall']['sr'],
                    spatial_sr=bs['libero_spatial']['sr'],
                    object_unsealed_sr=bs['libero_object']['sr'],
                    goal_sr=bs['libero_goal']['sr'],
                    libero_10_sr=bs['libero_10']['sr'],
                ))

    print('STAGE8_CPU_REPLAY_AND_SCORING_COMPLETE', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
