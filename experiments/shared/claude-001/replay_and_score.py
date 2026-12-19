"""Independent CPU-only physics replay and unified 4-sentinel scoring for claude-001.

1. Replays all 256 formal pi0.5 trajectories (160 E0, 48 E1, 48 E4-static) on CPU without rendering or CUDA.
2. Replays all 192 archived codex-011 diagnostic trajectories (SmolVLA & OpenVLA-OFT, E1 & E4-static) on CPU
   to recover per-frame finger contact identities under the frozen 021 dual-tier + 20-step retention protocol.
3. Unifies all 4 sentinel policies (INTACT-zero, SmolVLA, OpenVLA-OFT, pi0.5) across E0 (n=160, 40 quartets)
   and the core 48-condition 3-probe battery (E0 / E1 / E4-static).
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
sys.path.insert(0, str(SHARED / 'codex-021'))
sys.path.insert(0, str(SHARED / 'codex-002'))

from pi_worker import NORM, SOURCE, TOKENIZER, WEIGHTS, sha  # noqa: E402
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


def expand_runs(runs: list[list[int]]) -> list[int]:
    return [int(bits) for count, bits in runs for _ in range(int(count))]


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


def verify_pi05_actions(a: np.ndarray, raw: np.ndarray, row: dict, cut: int, length: int, ev_mod) -> None:
    count = (length + 4) // 5
    assert (row['cut'], row['steps'], row['calls']) == (cut, length, count)
    assert (row['queue_before_reset'], row['queue_after_reset']) == (int(cut == 130), 0)
    assert row['queue'] == ev_mod.digest(np.uint8([4 - (i % 5) for i in range(length)]))
    assert raw.shape == (count, 10, 7) and a.shape == (length, 7)
    assert raw.dtype == a.dtype == np.float32 and np.isfinite(raw).all()
    assert ev_mod.digest(a) == row['actions'] and ev_mod.digest(raw) == row['chunks']
    assert ev_mod.digest(a[:5]) == row['first_chunk_sent']
    assert ev_mod.digest(raw[0]) == row['first_chunk_native']
    assert row['first_action'] == a[0].tolist()
    sent = raw[:, :5].reshape(-1, 7)[:length]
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


def replay_pi05_worker(work_str: str, task_id: int, init_idx: int) -> dict:
    assert __debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == ''
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(SHARED / 'codex-010'))
    from handoff import Observer, ev, oracle
    from run_pi05_formal import load_group_spec

    work = Path(work_str)
    raw_dir = work / 'raw'
    doc = json.loads((raw_dir / f'pi05-{task_id}-{init_idx}.raw.json').read_bytes())
    task_name, seed, specs = load_group_spec(work, task_id, init_idx)
    assert doc['task_id'] == task_id and doc['init'] == init_idx and doc['seed'] == seed
    assert doc['source_task'] == task_name
    assert doc['reference'] == sha(ev.BASE / 'phase4-reference.npz')

    gate = json.loads((SHARED / 'codex-018/pi05_gate_5090.json').read_bytes())
    model = doc['model']
    assert model['config'] == gate['checkpoint_config_sha256']
    assert model['checkpoint'] == gate['checkpoint_public_id']
    assert [model[k] for k in ('weights', 'norm', 'source', 'tokenizer')] == [WEIGHTS, NORM, SOURCE, TOKENIZER]
    assert model['torch'] == gate['torch_version'] and model['openpi'] == gate['upstream_commit']
    assert model['native'] == [10, 7] and model['horizon'] == 5 and not model['discrete_state_input']

    probes = CORE_PROBES if init_idx <= 2 else EXT_PROBES
    cells_by_name = {c['cell']: c for c in doc['cells']}
    assert set(cells_by_name) == set(CELLS)

    env = oracle.make_env(task_name)
    public_cells = []
    try:
        with np.load(raw_dir / f'pi05-{task_id}-{init_idx}.npz', allow_pickle=False) as f:
            for cell in CELLS:
                c_doc = cells_by_name[cell]
                row, _, _, o7, o11, _ = specs[cell]
                assert c_doc['target'] == row['target'] and c_doc['slot'] == row['target_slot']
                assert set(c_doc['arms']) == set(probes)
                arms_public = {}
                for arm, (cut, length) in probes.items():
                    rec = c_doc['arms'][arm]
                    a = f[f'{cell}__{arm}']
                    raw_chunks = f[f'{cell}__{arm}_chunks']
                    verify_pi05_actions(a, raw_chunks, rec, cut, length, ev)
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

    # Verify matched layout initial inputs across instruction swap.
    for a_cell, b_cell in ((public_cells[0], public_cells[1]), (public_cells[2], public_cells[3])):
        for key in ('initial', 'inputs'):
            assert a_cell['arms']['E0'][key] == b_cell['arms']['E0'][key]

    q_e0 = score_quartet({c['cell']: c['arms']['E0']['first_grasp'] for c in public_cells})
    return dict(
        schema='claude-001-pi05-group-v1',
        task_id=task_id,
        source_task=task_name,
        init=init_idx,
        seed=seed,
        tier=doc['tier'],
        gpu_index=doc['gpu_index'],
        model=model,
        quartet_e0=q_e0,
        cells=public_cells,
    )


def replay_011_worker(work_str: str, phase11_diag_str: str, model_key: str, task_id: int, init_idx: int) -> dict:
    assert __debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == ''
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(SHARED / 'codex-010'))
    from handoff import Observer, ev, oracle
    from run_pi05_formal import load_group_spec

    work = Path(work_str)
    p11 = Path(phase11_diag_str)
    task_name, seed, specs = load_group_spec(work, task_id, init_idx)
    env = oracle.make_env(task_name)
    out = {}
    try:
        for branch, arm, cut, length in (('approach', 'E1', 36, 244), ('drop', 'E4-static', 130, 235)):
            pub_json = json.loads((SHARED / f'codex-011/diagnostic/{model_key}-{task_id}-{init_idx}-{branch}.json').read_bytes())
            assert pub_json['task'] == task_name and pub_json['index'] == init_idx
            pub_rows = {r['cell']: r for r in pub_json['rows']}
            with np.load(p11 / f'{model_key}-{task_id}-{init_idx}-{branch}.npz', allow_pickle=False) as f:
                for cell in CELLS:
                    full_actions = f[cell]
                    assert full_actions.shape == (cut + length, 7)
                    suffix = np.asarray(full_actions[cut:], dtype=np.float32)
                    p_row = pub_rows[cell]
                    assert ev.digest(suffix) == p_row['actions']
                    rep = cpu_replay_trace(env, specs[cell], cut, suffix, ev, Observer, oracle)
                    assert rep['runs'] == p_row['runs']
                    assert rep['checkpoints'] == {k: v['state'] for k, v in p_row['checkpoints'].items()}
                    row, _, _, _, o11, _ = specs[cell]
                    out.setdefault(cell, dict(
                        cell=cell,
                        slot=row['target_slot'],
                        target=row['target'],
                        A=row['A'],
                        B=row['B'],
                        arms={},
                    ))['arms'][arm] = dict(
                        cut=cut,
                        steps=length,
                        oracle_reference=o11['reference'],
                        confirmed=rep['confirmed'],
                        first_grasp=rep['first_grasp'],
                        grasp_t=rep['grasp_t'],
                        score=rep['score'],
                        actions=p_row['actions'],
                        events_sha256=rep['events_sha256'],
                    )
    finally:
        env.close()
    return dict(model=model_key, task_id=task_id, source_task=task_name, init=init_idx, seed=seed, cells=[out[c] for c in CELLS])


def load_rescored_007_017_e0() -> dict[str, list[dict]]:
    table = {}
    with (SHARED / 'codex-004/physical_v1.csv').open(encoding='utf-8', newline='') as f:
        for r in csv.DictReader(f):
            table[r['source_task'], int(r['init_index']), r['cell']] = r

    nat17_cond = {}
    with (SHARED / 'codex-017/diagnostic/natural_conditions.csv').open(encoding='utf-8', newline='') as f:
        for r in csv.DictReader(f):
            nat17_cond[r['model'], int(r['task']), int(r['init']), r['cell']] = r

    nat17_masks = {}
    for line in (SHARED / 'codex-017/diagnostic/natural.jsonl').read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        doc = json.loads(line)
        m_name, t_str, i_str = doc['stem'].split('-')
        for r in doc['rows']:
            nat17_masks[m_name, int(t_str), int(i_str), r['cell']] = r

    by_model: dict[str, list[dict]] = {'intact': [], 'smol': [], 'oft': []}
    for m_name in ('intact', 'smol', 'oft'):
        for t_id in DIAGNOSTIC_TASKS:
            for idx in range(10):
                d7 = json.loads((SHARED / f'codex-007/diagnostic/{m_name}-{t_id}-{idx}.json').read_bytes())
                cells_out = []
                task_name = d7['rows'][0]['source_task']
                seed = d7['rows'][0]['seed']
                for r7 in d7['rows']:
                    cell = r7['cell']
                    p_row = table[task_name, idx, cell]
                    m17 = nat17_masks[m_name, t_id, idx, cell]
                    c17 = nat17_cond[m_name, t_id, idx, cell]
                    codes = expand_runs(r7['runs'])
                    assert len(codes) == 280
                    fg, gt = first_grasp_from_codes(codes)
                    assert fg == r7['first_grasp'] and gt == r7['grasp_t']
                    j = int(p_row['target'] == p_row['B'])
                    other_j = 1 - j
                    tvals = [(c >> (7 * j)) & 127 for c in codes]
                    contacts = [m17['masks'].get(str(step), {}) for step in range(1, 281)]
                    sc = score(tvals, contacts, p_row['target'])
                    assert int(sc['strict']) == int(c17['strict'])
                    assert int(sc['relaxed']) == int(c17['relaxed'])
                    sc['first_grasp'] = fg
                    sc['first_grasp_t'] = gt
                    sc['first_grasp_correct'] = (fg == cell[-1])
                    sc['other_candidate_grasp_ever'] = any(((c >> (7 * other_j)) & 4) != 0 for c in codes)
                    cells_out.append(dict(
                        cell=cell,
                        slot=p_row['target_slot'],
                        target=p_row['target'],
                        A=p_row['A'],
                        B=p_row['B'],
                        arms={'E0': dict(
                            cut=0,
                            steps=280,
                            first_chunk_sent=r7['chunk_hash'],
                            actions=r7['actions_hash'],
                            source_done=r7['source_done'],
                            first_grasp=fg,
                            grasp_t=gt,
                            score=sc,
                        )},
                    ))
                q_e0 = score_quartet({c['cell']: c['arms']['E0']['first_grasp'] for c in cells_out})
                by_model[m_name].append(dict(
                    model=m_name,
                    task_id=t_id,
                    source_task=task_name,
                    init=idx,
                    seed=seed,
                    quartet_e0=q_e0,
                    cells=cells_out,
                ))
    return by_model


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

    # Quartet patterns (40 quartets) and paired instruction-change analysis (80 layout pairs).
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


def write_csvs(out_dir: Path, pi05_groups: list[dict], e0_all: dict[str, dict], core48_all: dict[str, dict]) -> None:
    # 1. Condition-level CSV for all 160 pi0.5 cells.
    cond_fields = [
        'task_id', 'source_task', 'init', 'seed', 'cell', 'slot', 'target',
        'e0_first_grasp', 'e0_grasp_t', 'e0_first_correct', 'e0_strict', 'e0_relaxed', 'e0_strict20',
        'e0_endpoint_strict_loss', 'e0_other_total3', 'e0_other_run3',
        'e1_strict', 'e1_relaxed', 'e1_strict20', 'e1_other_run3',
        'e4_confirmed', 'e4_oracle_ref', 'e4_regrasp', 'e4_relift', 'e4_strict', 'e4_relaxed',
        'e4_strict20', 'e4_other_total3', 'e4_other_run3',
    ]
    with (out_dir / 'pi05_conditions.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cond_fields)
        w.writeheader()
        for g in sorted(pi05_groups, key=lambda x: (x['task_id'], x['init'])):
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

    # 2. 4-sentinel Stage 5 E0 (160 cells) comparison CSV.
    e0_fields = [
        'model', 'slice', 'n', 'first_grasp_correct', 'first_grasp_wrong', 'first_grasp_none',
        'grasp_ever', 'lift_ever', 'carry_ever', 'inside_ever', 'strict_ever',
        'strict', 'relaxed', 'relaxed_only', 'followed', 'strict20',
        'endpoint_strict_loss', 'other_total3', 'other_run3',
    ]
    with (out_dir / 'cross_model_e0_160.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=e0_fields)
        w.writeheader()
        for m in ('intact', 'smol', 'oft', 'pi05'):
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

    # 3. Core 48-condition 3-probe comparison CSV.
    c48_fields = [
        'model', 'arm', 'stratum', 'n', 'regrasp', 'relift', 'grasp_ever', 'lift_ever', 'inside_ever',
        'strict_ever', 'strict', 'relaxed', 'relaxed_only', 'followed', 'strict20',
        'endpoint_strict_loss', 'other_total3', 'other_run3',
    ]
    with (out_dir / 'cross_model_core48.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=c48_fields)
        w.writeheader()
        for m, arms_dict in core48_all.items():
            for arm, strata_dict in arms_dict.items():
                for stratum, d in strata_dict.items():
                    row = {'model': m, 'arm': arm, 'stratum': stratum}
                    for k in c48_fields[3:]:
                        row[k] = d.get(k, '')
                    w.writerow(row)


def main() -> int:
    if not __debug__ or os.environ.get('CUDA_VISIBLE_DEVICES') != '':
        raise RuntimeError('Enable assertions and set CUDA_VISIBLE_DEVICES="" for CPU-only replay')
    p = argparse.ArgumentParser()
    p.add_argument('work', type=Path)
    p.add_argument('--phase11-diag', type=Path, required=True)
    p.add_argument('--out-dir', type=Path, default=HERE)
    p.add_argument('--workers', type=int, default=16)
    args = p.parse_args()

    out_dir = args.out_dir.resolve()
    diag_dir = out_dir / 'diagnostic'
    diag_dir.mkdir(parents=True, exist_ok=True)

    pi05_pairs = [(t, i) for t in DIAGNOSTIC_TASKS for i in range(10)]
    p11_jobs = [(m, t, i) for m in ('smol', 'oft') for t in DIAGNOSTIC_TASKS for i in range(3)]

    pi05_results = {}
    p11_results = {'smol': {}, 'oft': {}}

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        fut_pi = {
            pool.submit(replay_pi05_worker, str(args.work.resolve()), t, i): (t, i)
            for t, i in pi05_pairs
        }
        fut_11 = {
            pool.submit(replay_011_worker, str(args.work.resolve()), str(args.phase11_diag.resolve()), m, t, i): (m, t, i)
            for m, t, i in p11_jobs
        }
        for fut in as_completed(fut_pi):
            t, i = fut_pi[fut]
            res = fut.result()
            pi05_results[t, i] = res
            print(f'[cpu-verified] pi05-{t}-{i} ({res["tier"]})', flush=True)
        for fut in as_completed(fut_11):
            m, t, i = fut_11[fut]
            p11_results[m][t, i] = fut.result()
            print(f'[cpu-verified] 011-{m}-{t}-{i}', flush=True)

    assert len(pi05_results) == 40
    pi05_ordered = [pi05_results[t, i] for t, i in pi05_pairs]
    model_meta = pi05_ordered[0]['model']
    assert all(g['model'] == model_meta for g in pi05_ordered)

    for g in pi05_ordered:
        g_copy = dict(g)
        del g_copy['model']
        dest = diag_dir / f'pi05-{g["task_id"]}-{g["init"]}.json'
        tmp = dest.with_suffix('.tmp')
        tmp.write_text(json.dumps(g_copy, separators=(',', ':'), allow_nan=False) + '\n', encoding='utf-8')
        tmp.replace(dest)

    e0_existing = load_rescored_007_017_e0()
    e0_all = {
        'intact': summarize_e0_160(e0_existing['intact']),
        'smol': summarize_e0_160(e0_existing['smol']),
        'oft': summarize_e0_160(e0_existing['oft']),
        'pi05': summarize_e0_160(pi05_ordered),
    }

    # Merge E0 (init 0..2) with replayed 011 E1 + E4-static for SmolVLA and OpenVLA-OFT.
    merged_core = {}
    for m in ('smol', 'oft'):
        e0_map = {(g['task_id'], g['init']): g for g in e0_existing[m] if g['init'] <= 2}
        groups_m = []
        for t in DIAGNOSTIC_TASKS:
            for i in range(3):
                g_e0 = {c['cell']: c for c in e0_map[t, i]['cells']}
                g_11 = {c['cell']: c for c in p11_results[m][t, i]['cells']}
                merged_cells = []
                for cell in CELLS:
                    c_merged = dict(g_11[cell])
                    c_merged['arms'] = {'E0': g_e0[cell]['arms']['E0'], **g_11[cell]['arms']}
                    merged_cells.append(c_merged)
                groups_m.append(dict(task_id=t, init=i, cells=merged_cells))
        merged_core[m] = groups_m

    core48_all = {
        'intact': summarize_core48([g for g in e0_existing['intact'] if g['init'] <= 2], arms=('E0',)),
        'smol': summarize_core48(merged_core['smol'], arms=('E0', 'E1', 'E4-static')),
        'oft': summarize_core48(merged_core['oft'], arms=('E0', 'E1', 'E4-static')),
        'pi05': summarize_core48([g for g in pi05_ordered if g['init'] <= 2], arms=('E0', 'E1', 'E4-static')),
    }

    write_csvs(out_dir, pi05_ordered, e0_all, core48_all)

    summary_doc = dict(
        schema='claude-001-formal-summary-v1',
        accepted=True,
        sealed_holdout_tasks=[7, 8, 9],
        sealed_holdout_touched=False,
        pi05_formal_trajectories=dict(E0=160, E1=48, E4_static=48, total=256),
        archived_011_cpu_replayed_trajectories=dict(smol=96, oft=96, total=192),
        pi05_model=model_meta,
        stage5_e0_160=e0_all,
        core48_3probe=core48_all,
    )
    tmp_sum = out_dir / 'summary.tmp'
    tmp_sum.write_text(json.dumps(summary_doc, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    tmp_sum.replace(out_dir / 'summary.json')
    print('[done] wrote summary.json and cross-model CSV tables', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
