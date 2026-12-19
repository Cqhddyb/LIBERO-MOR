"""Independent CPU-only physics replay and unified 5-model scoring for claude-002.

- Mode 'dev': replays Step 01 task 0 / init 0 dev quartet (12 horizon=10 E0/E1/E4-static trajectories
  plus 4 horizon=5 dev E0 sensitivity trajectories; formal_n=0) and writes dev_summary.json.
- Mode 'diagnostic': replays all 256 formal pi0-fast trajectories (tasks 3-6, 160 E0 + 48 E1 + 48 E4-static)
  on CPU without CUDA or rendering, verifies every hash/event/contact stream, and merges with claude-001's
  verified 4-sentinel summaries into 5-model Stage 5/6 comparison tables.
"""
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

from pifast_worker import (  # noqa: E402
    CHECKPOINT_PUBLIC_ID,
    FAST_REV,
    MANIFEST,
    META,
    NORM,
    SOURCE,
    TOKENIZER,
    sha,
)
from score21 import score  # noqa: E402
from scoring import PATTERNS, score_quartet  # noqa: E402

CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
DIAGNOSTIC_TASKS = (3, 4, 5, 6)
CORE_PROBES = {'E0': (0, 280), 'E1': (36, 244), 'E4-static': (130, 235)}
EXT_PROBES = {'E0': (0, 280)}
HELD_A = 1 << 2
HELD_B = 1 << 9
HELD_OTHER = 1 << 14
HELD_ANY = HELD_A | HELD_B | HELD_OTHER


def first_grasp_from_codes(codes: list[int]) -> tuple[str, int | None]:
    for t, bits in enumerate(codes, 1):
        h = bits & HELD_ANY
        if h:
            if h == HELD_A:
                return 'A', t
            if h == HELD_B:
                return 'B', t
            return 'other', t
    return 'none', None


def verify_pifast_actions(
    a: np.ndarray,
    raw: np.ndarray,
    row: dict,
    cut: int,
    length: int,
    horizon: int,
    expected_before: int,
    ev_mod,
) -> None:
    count = (length + horizon - 1) // horizon
    assert (row['cut'], row['steps'], row['calls'], row['horizon']) == (cut, length, count, horizon)
    assert (row['queue_before_reset'], row['queue_after_reset']) == (expected_before, 0)
    assert row['queue'] == ev_mod.digest(np.uint8([(horizon - 1) - (i % horizon) for i in range(length)]))
    assert raw.shape == (count, 10, 7) and a.shape == (length, 7)
    assert raw.dtype == a.dtype == np.float32 and np.isfinite(raw).all()
    assert ev_mod.digest(a) == row['actions'] and ev_mod.digest(raw) == row['chunks']
    assert ev_mod.digest(a[:horizon]) == row['first_chunk_sent']
    assert ev_mod.digest(raw[0]) == row['first_chunk_native']
    assert row['first_action'] == a[0].tolist()
    sent = raw[:, :horizon].reshape(-1, 7)[:length]
    assert row['clipped_sent'] == int(np.sum(np.abs(sent) > 1.0))
    np.testing.assert_array_equal(a, np.clip(sent, -1.0, 1.0))


def cpu_replay_trace(env, cell_spec, cut: int, actions: np.ndarray, ev_mod, Observer_cls, oracle_mod):
    row, ref, source, o7, o11, prefix = cell_spec
    ids = oracle_mod.handover(env, ref, row, source)
    init_hash = ev_mod.state_hash(env.get_sim_state())
    assert init_hash == o7['handover_hash']
    if o11 is not None:
        assert init_hash == o11['initial']

    obs = Observer_cls()
    obs.start(env, row)
    detector = ev_mod.Fingers(env)
    target = row['target']
    j = int(target == row['B'])
    other = obs.names[1 - j]
    body = ids[j]
    grasp_xyz = oracle_mod.grasp_pose(env.sim.model._model, obs.d, body)[0]
    states = hashlib.sha256()
    masks, target_values, full_codes = [], [], []
    done_t = None
    confirmed = None
    points = {}
    z110 = None

    seq = [*prefix[:cut], *actions] if cut > 0 else list(actions)
    for t, a in enumerate(seq, 1):
        _, _, done, _ = env.step(np.asarray(a, dtype=np.float32 if t > cut else np.float64).copy())
        env.sim.forward()
        ev_mod.healthy(env)
        if done and done_t is None:
            done_t = t
        state = env.get_sim_state()
        states.update(np.asarray(state, dtype='<f8').tobytes())
        mask, held = detector.observe()
        now = ev_mod.inside(env, target), ev_mod.inside(env, other)
        obs.record(mask, held, now)
        masks.append({k: int(v) for k, v in mask.items()})
        full_bits = obs.runs[-1][1]
        full_codes.append(full_bits)
        tbits = (full_bits >> (7 * j)) & 127
        assert bool(tbits & 32) == now[0] and bool(tbits & 4) == (target in held)
        target_values.append(tbits)
        if t > cut:
            continue
        assert o11 is not None
        if t in (36, 110, 130):
            pt = o11['checkpoints'][str(t)]
            points[str(t)] = ev_mod.state_hash(state)
            assert pt['state'] == points[str(t)]
            assert pt['events'] == hashlib.sha256(json.dumps(obs.runs).encode()).hexdigest()
        if t == 36:
            delta = obs.d.site_xpos[obs.hand] - grasp_xyz
            assert np.linalg.norm(delta[:2]) <= 0.030 and 0.100 <= delta[2] <= 0.170
            assert not mask and not any(now)
        if t == 110:
            z110 = float(obs.d.xpos[body, 2])
            assert (tbits & 8) and not any(now)
        if t > 110:
            assert not any(now)
        if t == 130:
            confirmed = all(target not in m for m in masks[-3:])
            assert confirmed and all(target not in m for m in masks[-5:])
            assert z110 is not None and z110 - obs.d.xpos[body, 2] >= 0.050

    suffix_codes = full_codes[cut:]
    fg, gt = first_grasp_from_codes(suffix_codes)
    other_j = 1 - j
    alt_grasp_ever = any(((c >> (7 * other_j)) & 4) != 0 for c in suffix_codes)
    sc = score(target_values[cut:], masks[cut:], target)
    if cut == 130:
        sc.update(regrasp=sc['grasp_first'] is not None, relift=sc['lift_first'] is not None)
    sc['first_grasp'] = fg
    sc['first_grasp_t'] = gt
    sc['first_grasp_correct'] = (fg == row['cell'][-1])
    sc['other_candidate_grasp_ever'] = alt_grasp_ever
    events_sha = hashlib.sha256(json.dumps([obs.runs, masks], sort_keys=True).encode()).hexdigest()
    return dict(
        initial=init_hash,
        checkpoints=points,
        states=states.hexdigest(),
        runs=obs.runs,
        masks=masks,
        source_done=done_t,
        confirmed=confirmed,
        first_grasp=fg,
        grasp_t=gt,
        score=sc,
        events_sha256=events_sha,
        verified_steps=len(target_values),
    )


def replay_group_worker(work_str: str, gate_str: str, mode: str, stem: str, task_id: int, init_idx: int, horizon: int, e0_only: bool) -> dict:
    assert __debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == ''
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(SHARED / 'codex-010'))
    from handoff import Observer, ev, oracle
    from run_pifast import expected_queue_before, load_group_spec

    work = Path(work_str)
    raw_dir = work / ('raw_dev' if mode == 'dev' else 'raw')
    doc = json.loads((raw_dir / f'{stem}.raw.json').read_bytes())
    task_name, seed, specs = load_group_spec(work, task_id, init_idx, mode=mode)
    assert doc['task_id'] == task_id and doc['init'] == init_idx and doc['seed'] == seed
    assert doc['source_task'] == task_name and doc['horizon'] == horizon
    assert doc['reference'] == sha(ev.BASE / 'phase4-reference.npz')

    gate = json.loads(Path(gate_str).read_bytes())
    assert gate['pass'] and gate['checkpoint_public_id'] == CHECKPOINT_PUBLIC_ID
    model = doc['model']
    assert model['checkpoint'] == CHECKPOINT_PUBLIC_ID and model['config_name'] == 'pi0_fast_libero'
    assert [model[k] for k in ('params_meta', 'params_manifest', 'norm', 'source', 'tokenizer', 'fast_tokenizer_rev')] == [
        META,
        MANIFEST,
        NORM,
        SOURCE,
        TOKENIZER,
        FAST_REV,
    ]
    assert model['openpi'] == '215abfb' and model['native'] == [10, 7] and model['horizon'] == horizon
    assert model['uses_proprio'] is True and model['discrete_state_input'] is True and model['extra_delta_transform'] is True
    assert model.get('use_quantile_norm') is False

    probes = EXT_PROBES if e0_only else (CORE_PROBES if (mode == 'dev' or init_idx <= 2) else EXT_PROBES)
    cells_by_name = {c['cell']: c for c in doc['cells']}
    assert set(cells_by_name) == set(CELLS)

    env = oracle.make_env(task_name)
    public_cells = []
    try:
        with np.load(raw_dir / f'{stem}.npz', allow_pickle=False) as f:
            for ci, cell in enumerate(CELLS):
                c_doc = cells_by_name[cell]
                row, _, _, o7, o11, _ = specs[cell]
                assert c_doc['target'] == row['target'] and c_doc['slot'] == row['target_slot']
                assert set(c_doc['arms']) == set(probes)
                arms_public = {}
                for arm, (cut, length) in probes.items():
                    rec = c_doc['arms'][arm]
                    a = f[f'{cell}__{arm}']
                    raw_chunks = f[f'{cell}__{arm}_chunks']
                    exp_before = expected_queue_before(ci, arm, probes, horizon)
                    verify_pifast_actions(a, raw_chunks, rec, cut, length, horizon, exp_before, ev)
                    rep = cpu_replay_trace(env, specs[cell], cut, a, ev, Observer, oracle)
                    assert rep['checkpoints'] == rec['checkpoints']
                    assert rep['source_done'] == rec['source_done']
                    assert rep['states'] == rec['states']
                    assert rep['runs'] == rec['events']
                    assert rep['masks'] == rec['contacts']
                    assert rep['first_grasp'] == rec['first_grasp'] and rep['grasp_t'] == rec['grasp_t']
                    expected_inputs = (
                        o11['checkpoints'][str(cut)]['inputs']
                        if (cut > 0 and o11 is not None)
                        else o7['input_hashes']
                    )
                    assert rec['inputs'] == expected_inputs and 0.0 <= rec['max_abs'] <= 1e-6
                    arms_public[arm] = dict(
                        cut=cut,
                        steps=length,
                        horizon=horizon,
                        initial=rec['initial'],
                        max_abs=rec['max_abs'],
                        inputs=rec['inputs'],
                        checkpoints=rec['checkpoints'],
                        oracle_reference=rec['oracle_reference'],
                        confirmed=rep['confirmed'],
                        queue_before_reset=rec['queue_before_reset'],
                        queue_after_reset=rec['queue_after_reset'],
                        calls=rec['calls'],
                        queue=rec['queue'],
                        clipped_sent=rec['clipped_sent'],
                        first_chunk_sent=rec['first_chunk_sent'],
                        first_chunk_native=rec['first_chunk_native'],
                        chunks=rec['chunks'],
                        actions=rec['actions'],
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
                    arms=arms_public,
                ))
    finally:
        env.close()

    for a_cell, b_cell in ((public_cells[0], public_cells[1]), (public_cells[2], public_cells[3])):
        for key in ('initial', 'inputs'):
            assert a_cell['arms']['E0'][key] == b_cell['arms']['E0'][key]

    q_e0 = score_quartet({c['cell']: c['arms']['E0']['first_grasp'] for c in public_cells})
    return dict(
        schema='claude-002-pifast-group-v1',
        mode=mode,
        formal_n=0 if mode == 'dev' else sum(len(c['arms']) for c in public_cells),
        task_id=task_id,
        source_task=task_name,
        init=init_idx,
        seed=seed,
        horizon=horizon,
        tier=doc['tier'],
        gpu_index=doc['gpu_index'],
        model=model,
        quartet_e0=q_e0,
        cells=public_cells,
    )


def aggregate_arm(samples: list[dict], arm: str) -> dict:
    scores = [s['score'] for s in samples]
    out = dict(n=len(scores))
    for name in ('near', 'touch', 'grasp', 'lift', 'carry', 'inside', 'strict', 'relaxed'):
        out[name + '_ever'] = sum(sc[name + '_first'] is not None for sc in scores)
    for name in (
        'strict', 'relaxed', 'relaxed_only', 'followed', 'inside20', 'strict20', 'relaxed20',
        'any_later_strict_loss', 'outside_after_strict', 'endpoint_strict_loss',
        'other_total3', 'other_run3', 'first_grasp_correct', 'other_candidate_grasp_ever',
    ):
        out[name] = sum(sc.get(name) is True for sc in scores)
    out['basket_only_any'] = sum(sc['basket_only_steps'] > 0 for sc in scores)
    out['first_grasp_wrong'] = sum(sc['first_grasp'] in ('A', 'B', 'other') and not sc['first_grasp_correct'] for sc in scores)
    out['first_grasp_none'] = sum(sc['first_grasp'] == 'none' for sc in scores)
    if arm == 'E4-static':
        out['regrasp'] = sum(sc.get('regrasp') is True for sc in scores)
        out['relift'] = sum(sc.get('relift') is True for sc in scores)
    return out


def summarize_e0_160(groups: list[dict]) -> dict:
    assert len(groups) == 40
    all_cells = [(g['task_id'], g['init'], c) for g in groups for c in g['cells']]
    assert len(all_cells) == 160
    summary = {
        'overall': aggregate_arm([c['arms']['E0'] for _, _, c in all_cells], 'E0'),
        'by_slot': {},
        'by_cell': {},
        'by_task': {},
        'leave_one_task_out': {},
    }
    for slot in ('Slot_A', 'Slot_B'):
        summary['by_slot'][slot] = aggregate_arm(
            [c['arms']['E0'] for _, _, c in all_cells if c['slot'] == slot], 'E0'
        )
    for cell in CELLS:
        summary['by_cell'][cell] = aggregate_arm(
            [c['arms']['E0'] for _, _, c in all_cells if c['cell'] == cell], 'E0'
        )
    for t_id in DIAGNOSTIC_TASKS:
        summary['by_task'][str(t_id)] = aggregate_arm(
            [c['arms']['E0'] for tid, _, c in all_cells if tid == t_id], 'E0'
        )
        summary['leave_one_task_out'][f'drop_{t_id}'] = aggregate_arm(
            [c['arms']['E0'] for tid, _, c in all_cells if tid != t_id], 'E0'
        )

    pattern_counts = {v: 0 for v in PATTERNS.values()}
    pattern_counts['mixed'] = 0
    all_four_first_correct = 0
    all_four_strict = 0
    chunk_changed_pairs = 0
    both_first_correct_pairs = 0
    both_strict_pairs = 0
    for g in groups:
        q = g['quartet_e0']
        pattern_counts[q['pattern']] = pattern_counts.get(q['pattern'], 0) + 1
        if q['all_correct']:
            all_four_first_correct += 1
        cmap = {c['cell']: c['arms']['E0'] for c in g['cells']}
        if all(cmap[cell]['score']['strict'] for cell in CELLS):
            all_four_strict += 1
        for c_a, c_b in (('original_A', 'original_B'), ('swapped_A', 'swapped_B')):
            ra, rb = cmap[c_a], cmap[c_b]
            if ra['first_chunk_sent'] != rb['first_chunk_sent']:
                chunk_changed_pairs += 1
            if ra['score']['first_grasp_correct'] and rb['score']['first_grasp_correct']:
                both_first_correct_pairs += 1
            if ra['score']['strict'] and rb['score']['strict']:
                both_strict_pairs += 1

    summary['quartets'] = dict(
        n_quartets=len(groups),
        all_four_first_grasp_correct=all_four_first_correct,
        all_four_strict=all_four_strict,
        patterns=pattern_counts,
        n_layout_pairs=len(groups) * 2,
        first_chunk_changed=chunk_changed_pairs,
        both_first_grasp_correct=both_first_correct_pairs,
        both_strict=both_strict_pairs,
    )
    return summary


def summarize_core48(groups_init02: list[dict], arms: tuple[str, ...] = ('E0', 'E1', 'E4-static')) -> dict:
    assert len(groups_init02) == 12
    cells = [c for g in groups_init02 for c in g['cells']]
    assert len(cells) == 48
    out = {}
    for arm in arms:
        out[arm] = {}
        for slot in ('all', 'Slot_A', 'Slot_B'):
            sub = [c['arms'][arm] for c in cells if slot in ('all', c['slot'])]
            if arm == 'E4-static':
                confirmed_sub = [a for a in sub if a['confirmed']]
                out[arm][slot] = aggregate_arm(confirmed_sub, arm)
                witness_sub = [a for a in confirmed_sub if a['oracle_reference'] == 'pass']
                out[arm][slot + '_default_witness'] = aggregate_arm(witness_sub, arm)
            else:
                out[arm][slot] = aggregate_arm(sub, arm)
    return out


def write_csvs(out_dir: Path, pifast_groups: list[dict], e0_all: dict[str, dict], core48_all: dict[str, dict]) -> None:
    cond_fields = [
        'task_id', 'source_task', 'init', 'seed', 'cell', 'slot', 'target',
        'e0_first_grasp', 'e0_grasp_t', 'e0_first_correct', 'e0_strict', 'e0_relaxed', 'e0_strict20',
        'e0_endpoint_strict_loss', 'e0_other_total3', 'e0_other_run3',
        'e1_strict', 'e1_relaxed', 'e1_strict20', 'e1_other_run3',
        'e4_confirmed', 'e4_oracle_ref', 'e4_regrasp', 'e4_relift', 'e4_strict', 'e4_relaxed',
        'e4_strict20', 'e4_other_total3', 'e4_other_run3',
    ]
    with (out_dir / 'pifast_conditions.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cond_fields)
        w.writeheader()
        for g in sorted(pifast_groups, key=lambda x: (x['task_id'], x['init'])):
            for c in g['cells']:
                e0 = c['arms']['E0']
                s0 = e0['score']
                e1 = c['arms'].get('E1')
                s1 = e1['score'] if e1 else {}
                e4 = c['arms'].get('E4-static')
                s4 = e4['score'] if e4 else {}
                w.writerow(dict(
                    task_id=g['task_id'],
                    source_task=g['source_task'],
                    init=g['init'],
                    seed=g['seed'],
                    cell=c['cell'],
                    slot=c['slot'],
                    target=c['target'],
                    e0_first_grasp=e0['first_grasp'],
                    e0_grasp_t=e0['grasp_t'],
                    e0_first_correct=int(s0['first_grasp_correct']),
                    e0_strict=int(s0['strict']),
                    e0_relaxed=int(s0['relaxed']),
                    e0_strict20='' if s0['strict20'] is None else int(s0['strict20']),
                    e0_endpoint_strict_loss='' if s0['endpoint_strict_loss'] is None else int(s0['endpoint_strict_loss']),
                    e0_other_total3=int(s0['other_total3']),
                    e0_other_run3=int(s0['other_run3']),
                    e1_strict='' if not e1 else int(s1['strict']),
                    e1_relaxed='' if not e1 else int(s1['relaxed']),
                    e1_strict20='' if (not e1 or s1['strict20'] is None) else int(s1['strict20']),
                    e1_other_run3='' if not e1 else int(s1['other_run3']),
                    e4_confirmed='' if not e4 else int(bool(e4['confirmed'])),
                    e4_oracle_ref='' if not e4 else e4['oracle_reference'],
                    e4_regrasp='' if not e4 else int(s4['regrasp']),
                    e4_relift='' if not e4 else int(s4['relift']),
                    e4_strict='' if not e4 else int(s4['strict']),
                    e4_relaxed='' if not e4 else int(s4['relaxed']),
                    e4_strict20='' if (not e4 or s4['strict20'] is None) else int(s4['strict20']),
                    e4_other_total3='' if not e4 else int(s4['other_total3']),
                    e4_other_run3='' if not e4 else int(s4['other_run3']),
                ))

    e0_fields = [
        'model', 'slice', 'n', 'first_grasp_correct', 'first_grasp_wrong', 'first_grasp_none',
        'grasp_ever', 'lift_ever', 'carry_ever', 'inside_ever', 'strict_ever',
        'strict', 'relaxed', 'relaxed_only', 'followed', 'strict20',
        'endpoint_strict_loss', 'other_total3', 'other_run3',
    ]
    with (out_dir / 'cross_model5_e0_160.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=e0_fields)
        w.writeheader()
        for m in ('intact', 'smol', 'oft', 'pi05', 'pifast'):
            ms = e0_all[m]
            slices = [('overall', ms['overall'])]
            slices += [(f'cell:{c}', ms['by_cell'][c]) for c in CELLS]
            slices += [(f'slot:{s}', ms['by_slot'][s]) for s in ('Slot_A', 'Slot_B')]
            slices += [(f'task:{t}', ms['by_task'][str(t)]) for t in DIAGNOSTIC_TASKS]
            slices += [(f'loo:{k}', v) for k, v in ms['leave_one_task_out'].items()]
            for label, d in slices:
                row = {'model': m, 'slice': label}
                for k in e0_fields[2:]:
                    row[k] = d[k]
                w.writerow(row)

    c48_fields = [
        'model', 'arm', 'stratum', 'n', 'regrasp', 'relift', 'grasp_ever', 'lift_ever', 'inside_ever',
        'strict_ever', 'strict', 'relaxed', 'relaxed_only', 'followed', 'strict20',
        'endpoint_strict_loss', 'other_total3', 'other_run3',
    ]
    with (out_dir / 'cross_model5_core48.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=c48_fields)
        w.writeheader()
        for m in ('intact', 'smol', 'oft', 'pi05', 'pifast'):
            arms_dict = core48_all[m]
            for arm, strata_dict in arms_dict.items():
                for stratum, d in strata_dict.items():
                    row = {'model': m, 'arm': arm, 'stratum': stratum}
                    for k in c48_fields[3:]:
                        row[k] = d.get(k, '')
                    w.writerow(row)


def run_dev_replay(work: Path, gate_path: Path, out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    h10 = replay_group_worker(str(work), str(gate_path), 'dev', 'pifast-dev-0-0-h10', 0, 0, 10, False)
    h5_raw = work / 'raw_dev' / 'pifast-dev-0-0-h5-e0.raw.json'
    h5 = (
        replay_group_worker(str(work), str(gate_path), 'dev', 'pifast-dev-0-0-h5-e0', 0, 0, 5, True)
        if h5_raw.is_file()
        else None
    )

    dev_arms = {
        arm: aggregate_arm([c['arms'][arm] for c in h10['cells']], arm)
        for arm in ('E0', 'E1', 'E4-static')
    }
    dev_doc = dict(
        schema='claude-002-pifast-dev-summary-v1',
        accepted=True,
        formal_n=0,
        sealed_holdout_tasks=[7, 8, 9],
        sealed_holdout_touched=False,
        task_id=0,
        source_task=h10['source_task'],
        init=0,
        seed=h10['seed'],
        contract_horizon=10,
        dev_trajectories_verified=12 + (4 if h5 is not None else 0),
        h10_quartet_e0=h10['quartet_e0'],
        h10_arms=dev_arms,
        h10_cells=h10['cells'],
        h5_e0_sensitivity=None
        if h5 is None
        else dict(
            horizon=5,
            quartet_e0=h5['quartet_e0'],
            overall=aggregate_arm([c['arms']['E0'] for c in h5['cells']], 'E0'),
            per_cell={
                c['cell']: {
                    'first_grasp': c['arms']['E0']['first_grasp'],
                    'grasp_t': c['arms']['E0']['grasp_t'],
                    'strict': c['arms']['E0']['score']['strict'],
                    'relaxed': c['arms']['E0']['score']['relaxed'],
                    'strict20': c['arms']['E0']['score']['strict20'],
                }
                for c in h5['cells']
            },
        ),
    )
    (out_dir / 'dev_summary.json').write_text(json.dumps(dev_doc, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(
        f"[dev-replay-ok] h10 E0={dev_arms['E0']['strict']}/4 E1={dev_arms['E1']['strict']}/4 "
        f"E4={dev_arms['E4-static']['strict']}/4",
        flush=True,
    )
    return 0


def run_diagnostic_replay(work: Path, gate_path: Path, out_dir: Path, workers: int) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    diag_dir = out_dir / 'diagnostic'
    diag_dir.mkdir(parents=True, exist_ok=True)

    jobs = [(t_id, idx, f'pifast-{t_id}-{idx}') for t_id in DIAGNOSTIC_TASKS for idx in range(10)]
    groups = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(
                replay_group_worker, str(work), str(gate_path), 'diagnostic', stem, t_id, idx, 10, False
            ): (t_id, idx, stem)
            for t_id, idx, stem in jobs
        }
        for fut in as_completed(futs):
            t_id, idx, stem = futs[fut]
            res = fut.result()
            groups.append(res)
            (diag_dir / f'{stem}.json').write_text(
                json.dumps(res, indent=2, allow_nan=False) + '\n', encoding='utf-8'
            )
            print(f'[cpu-replay-ok] {stem} verified', flush=True)

    groups.sort(key=lambda g: (g['task_id'], g['init']))
    assert len(groups) == 40

    c001 = json.loads((SHARED / 'claude-001/summary.json').read_bytes())
    assert c001['accepted'] is True

    pifast_e0 = summarize_e0_160(groups)
    pifast_core48 = summarize_core48([g for g in groups if g['init'] <= 2])

    e0_all = {
        'intact': c001['stage5_e0_160']['intact'],
        'smol': c001['stage5_e0_160']['smol'],
        'oft': c001['stage5_e0_160']['oft'],
        'pi05': c001['stage5_e0_160']['pi05'],
        'pifast': pifast_e0,
    }
    core48_all = {
        'intact': c001['core48_3probe']['intact'],
        'smol': c001['core48_3probe']['smol'],
        'oft': c001['core48_3probe']['oft'],
        'pi05': c001['core48_3probe']['pi05'],
        'pifast': pifast_core48,
    }

    write_csvs(out_dir, groups, e0_all, core48_all)

    summary = dict(
        schema='claude-002-formal-summary-v1',
        accepted=True,
        sealed_holdout_tasks=[7, 8, 9],
        sealed_holdout_touched=False,
        pifast_formal_trajectories={'E0': 160, 'E1': 48, 'E4_static': 48, 'total': 256},
        pifast_model=groups[0]['model'],
        causal_pair_openpi={
            'pair_id': 'pair_1_fm_vs_ar',
            'pi05': {
                'paradigm': 'PaliGemma + Continuous Flow Matching (uses_proprio=False, horizon=5)',
                'e0_strict': e0_all['pi05']['overall']['strict'],
                'e0_relaxed': e0_all['pi05']['overall']['relaxed'],
                'e0_first_grasp_correct': e0_all['pi05']['overall']['first_grasp_correct'],
                'quartet_patterns': e0_all['pi05']['quartets']['patterns'],
                'core48_e0_strict': core48_all['pi05']['E0']['all']['strict'],
                'core48_e1_strict': core48_all['pi05']['E1']['all']['strict'],
                'core48_e1_strict20': core48_all['pi05']['E1']['all']['strict20'],
                'core48_e4_regrasp': core48_all['pi05']['E4-static']['all']['regrasp'],
                'core48_e4_strict': core48_all['pi05']['E4-static']['all']['strict'],
            },
            'pifast': {
                'paradigm': 'PaliGemma + FAST Discrete AR + 8D State Tokens (uses_proprio=True, horizon=10)',
                'e0_strict': pifast_e0['overall']['strict'],
                'e0_relaxed': pifast_e0['overall']['relaxed'],
                'e0_first_grasp_correct': pifast_e0['overall']['first_grasp_correct'],
                'quartet_patterns': pifast_e0['quartets']['patterns'],
                'core48_e0_strict': pifast_core48['E0']['all']['strict'],
                'core48_e1_strict': pifast_core48['E1']['all']['strict'],
                'core48_e1_strict20': pifast_core48['E1']['all']['strict20'],
                'core48_e4_regrasp': pifast_core48['E4-static']['all']['regrasp'],
                'core48_e4_strict': pifast_core48['E4-static']['all']['strict'],
            },
        },
        stage5_e0_160=e0_all,
        core48_3probe=core48_all,
    )
    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(
        f"[formal-replay-ok] pi0-fast E0={pifast_e0['overall']['strict']}/160 "
        f"(relaxed={pifast_e0['overall']['relaxed']}/160) "
        f"E1={pifast_core48['E1']['all']['strict']}/48 "
        f"E4={pifast_core48['E4-static']['all']['strict']}/48",
        flush=True,
    )
    return 0


def main() -> int:
    if not __debug__ or os.environ.get('CUDA_VISIBLE_DEVICES') != '':
        raise RuntimeError('Enable assertions and set CUDA_VISIBLE_DEVICES="" for CPU-only replay')
    p = argparse.ArgumentParser()
    p.add_argument('work', type=Path)
    p.add_argument('--gate', type=Path, required=True)
    p.add_argument('--mode', choices=('dev', 'diagnostic'), default='diagnostic')
    p.add_argument('--out-dir', type=Path, default=HERE)
    p.add_argument('--workers', type=int, default=16)
    args = p.parse_args()
    if args.mode == 'dev':
        return run_dev_replay(args.work, args.gate, args.out_dir)
    return run_diagnostic_replay(args.work, args.gate, args.out_dir, args.workers)


if __name__ == '__main__':
    raise SystemExit(main())
