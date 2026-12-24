"""Fail-closed validation for the 024 step 08 extensions. No simulator imports."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / 'vla-diag-four-suite-core-probes'
OLD = HERE.parent / 'vla-diag-multimodel-and-pace'
sys.path[:0] = [str(CORE), str(OLD)]
import diagnostic_card as dc
from expansion_contract import check_manifest, MANIFEST_HASH, NATIVE, PINS
from pace_engine import aggregate_pace_tracks, PACE_REPRESENTATIVE_TASKS

GPU = 'NVIDIA GeForce RTX 4090'
SHARDS = {'tbdvla': (6, 3), 'molmoact2_libero': (12, 6)}
TRACKS = {'lockstep': 0, 'pace_budgeted_realtime': 0, 'synthetic_100ms': 2, 'synthetic_250ms': 5}
SR_KEYS = ('lockstep_sr', 'pace_budgeted_sr', 'synthetic_100ms_sr', 'synthetic_250ms_sr')
BASE = ('openvla_oft', 'pi05', 'univla', 'groot_n1', 'cogact', 'pi0_fast', 'smolvla', 'intact_zero')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def write(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + '\n').encode())


def specs():
    manifest = read(CORE / 'manifest_vla_diag_core_v1.json')
    check_manifest(manifest)
    core = manifest['episodes']
    pace = [e for e in core if e['task_uid'] in PACE_REPRESENTATIVE_TASKS
            and e['probe'] in ('s0', 'C3a_displacement') and e['init_index'] in (0, 1, 2)]
    require(Counter(e['probe'] for e in pace) == {'s0': 24, 'C3a_displacement': 15}, 'Pace selection')
    return core, pace


def contracts():
    return read(HERE.parents[2] / 'artifacts/model_io_contracts.json')


def applicable(core, contract):
    return [e for e in core if dc.resolve_probe_applicability(e['probe'], contract)['status'] == 'applicable']


def route_ok(route):
    # Host-specific hardware attestation for this run only, not a routing algorithm.
    g = route['cuda_physical_index']
    return (route['method'] == 'EGL_CUDA_DEVICE_NV' and type(g) is int and 0 <= g < 8
            and route['egl_index'] == (3, 2, 1, 0, 7, 6, 5, 4)[g])


def validate_gate(mid, gate):
    require(gate['model_id'] == mid and gate['gate_passed'] is True and
            gate['reset_determinism_max_abs_diff'] == 0 and gate['mujoco_imported_in_worker'] is False,
            f'{mid}: gate')
    if mid in BASE:
        # Do not turn a generic JAX banner into independent hardware evidence.
        require(gate['gpu_name'] == GPU or (mid in ('pi05', 'pi0_fast') and gate['gpu_name'] == 'CUDA_GPU'),
                f'{mid}: historical device')
        return
    pin = PINS['tbd' if mid == 'tbdvla' else 'molmo']
    require(gate['manifest_sha256'] == MANIFEST_HASH and gate['gpu_name'] == GPU and
            gate['revision'] == pin['revision'] and gate['precision'] == 'bfloat16' and
            gate['simulator_modules'] == [] and route_ok(gate['device_route']) and
            (gate['native_chunk_size'], gate['replan_horizon']) == NATIVE[mid], f'{mid}: binding')
    for field in ('proprio_perturbation', 'agentview_blackout', 'wrist_blackout', 'language_rebind'):
        require(0 < gate[field + '_max_abs_diff'] <= 2, f'{mid}: {field}')
    prior = read(HERE.parent / ('codex-024-b3-' + mid.replace('_libero', '')) / f'gate03_{mid}.json')
    ignored = ('sample_steady_infer_ms', 'device_route')
    require({k: v for k, v in gate.items() if k not in ignored} ==
            {k: v for k, v in prior.items() if k not in ignored}, f'{mid}: gate drift')


def validate_row(r, e, mid, track=None):
    fields = ('episode_id', 'task_uid', 'suite', 'probe', 'init_index')
    if not track:
        fields += ('seed', 'pair_group_id', 'instruction', 'task_name', 'primary_targets', 'dimension')
        require(r['cpu_replay_passed'] is True and r['cpu_terminal_state_exact'] is True, 'Core CPU')
    if track or mid in NATIVE:
        require(r['model_id'] == mid, 'Model swap')
    require(r.get('track') == track and all(r[x] == e[x] for x in fields), f'{mid}: episode mismatch')
    require(r['score']['horizon'] == e['max_steps'] and type(r['score']['strict']) is bool, 'Score/budget')
    if mid in NATIVE:
        cpu = r['cpu_replay']
        require(cpu['episode_id'] == e['episode_id'] and r['seed'] == e['seed'] and
                all(cpu[k] is True for k in ('passed', 'terminal_state_exact', 'handover_match', 'score_match')),
                f'{mid}: CPU parity')
        for key in ('executed_actions_sha256', 'handover_state_sha256', 'terminal_state_sha256'):
            require(re.fullmatch('[0-9a-f]{64}', r[key]), key)
        if not track:
            lat = r['replan_latencies_ms']
            require(len(lat) == math.ceil(e['max_steps'] / NATIVE[mid][1]) and
                    all(math.isfinite(t) and t > 0 for t in lat), 'Core replan horizon')
    if track:
        validate_clock(r, e['max_steps'], track, NATIVE[mid][1] if mid in NATIVE else None)


def validate_clock(row, steps, track, horizon):
    t = row['pace_telemetry']
    d = TRACKS[track]
    require(t['mode'] == ('synthetic_delay' if d else track) and t['synthetic_delay_steps'] == d and
            t['n_steps'] == steps and t['simulated_physical_ms'] == 50 * steps and
            0 <= t['starvation_steps'] <= steps and
            t['queue_starvation_rate'] == round(t['starvation_steps'] / steps, 6), 'Pace clock')
    lat = t['replan_latencies_ms']
    require(len(lat) == t['n_replans'] > 0 and all(math.isfinite(x) and x > 0 for x in lat) and
            abs(sum(lat) - t['total_infer_wall_ms']) <= 0.00051 * (1 + len(lat)), 'Pace latency')
    if not horizon:
        return  # Legacy traces did not archive the precise tick-boundary latencies.
    raw = row['replan_ms_raw']
    # Match the evaluator's Python 3.10 left-to-right sum at half-ms rounding boundaries.
    wall = 0.
    for ms in raw:
        wall += ms
    require([round(v, 3) for v in raw] == lat and round(wall, 3) == t['total_infer_wall_ms'], 'Raw latency')
    tick = starved = 0
    ages = []
    for ms in raw:
        require(tick < steps, 'Extra replan')
        wait = max(0, math.ceil(min(ms, 2500.) / 50) - 1) if track == 'pace_budgeted_realtime' else d
        starved += min(wait, steps - tick)
        ages.extend((j + 1)*50. for j in range(wait))
        start = min(ms, 2500.) if track == 'pace_budgeted_realtime' else d*50.
        ages.extend(start + j*50. for j in range(horizon))
        tick += wait + horizon
    require(tick >= steps and starved == t['starvation_steps'], 'Pace ticks')
    ages = ages[:steps]
    require(round(float(np.mean(ages)), 3) == t['mean_observation_age_ms'] and
            round(float(np.percentile(ages, 95)), 3) == t['p95_observation_age_ms'] and
            round(wall / (steps * 50.), 6) == t['rtf_episode'], 'Observation age or RTF')


def read_shards(root, mid, eps, pace, digest, *, partial=False):
    """Validate each key in its assigned shard before concatenation, never last-write-wins."""
    prefix = 'pace' if pace else 'episodes'
    mode = 'pace3' if pace else 'core560'
    n = SHARDS[mid][int(pace)]
    files = {root / f'{prefix}_{mid}_shard{i}of{n}.jsonl' for i in range(n)}
    actual = set(root.glob(f'{prefix}_{mid}_shard*.jsonl'))
    require(actual <= files if partial else actual == files, f'{mid}: {prefix} shard set')
    if not pace:
        reports = {root / f'cpu_replay_{mid}_shard{i}of{n}.json' for i in range(n)}
        found = set(root.glob(f'cpu_replay_{mid}_shard*.json'))
        require(found <= reports if partial else found == reports, 'Replay report set')
    result = []
    for i in range(n):
        f = root / f'{prefix}_{mid}_shard{i}of{n}.jsonl'
        if f not in actual:
            continue
        expected = {(e['episode_id'], t): e for e in eps[i::n] for t in (TRACKS if pace else [None])}
        rows = []
        with f.open('rb') as stream:
            for line in stream:
                if partial and not line.endswith(b'\n'):
                    break
                row = json.loads(line)
                key = row['episode_id'], row.get('track')
                require(key in expected, f'{f.name}: duplicate/foreign key {key}')
                validate_row(row, expected.pop(key), mid, key[1])
                b = row['run_binding']
                require(b['gate_sha256'] == digest and b['gpu_name'] == GPU and route_ok(b['device_route'])
                        and (b['shard_id'], b['num_shards'], b['mode']) == (i, n, mode), f'{f.name}: binding')
                rows.append(row)
        require(partial or not expected, f'{f.name}: missing keys')
        if not pace and not partial:
            report = read(root / f'cpu_replay_{mid}_shard{i}of{n}.json')
            require((report['model_id'], report['shard_id'], report['num_shards']) == (mid, i, n) and
                    all(report[k] == len(rows) for k in ('n_passed', 'n_replayed', 'n_terminal_state_exact')) and
                    report['replays'] == [r['cpu_replay'] for r in rows], 'CPU report mismatch')
        result.extend(rows)
    return result


def legacy_rows(root, mid, core, pace):
    def collect(prefix, episodes, tracks):
        waiting = {(e['episode_id'], t): e for e in episodes for t in tracks}
        result = []
        for f in sorted(root.glob(f'{prefix}_{mid}_shard*.jsonl')):
            for line in f.read_bytes().splitlines():
                r = json.loads(line)
                key = r['episode_id'], r.get('track')
                require(key in waiting, f'{mid}: unexpected or duplicate {key}')
                validate_row(r, waiting.pop(key), mid, key[1])
                result.append(r)
        require(not waiting, f'{mid}: missing {prefix} rows')
        return result
    return collect('episodes', core, [None]), collect('pace', pace, TRACKS)


def check_handover(core_rows, pace_rows):
    by_id = {}
    for r in core_rows + pace_rows:
        h = r['handover_state_sha256']
        require(by_id.setdefault(r['episode_id'], h) == h, 'Mismatch in matched initial states')
    # Post-run consistency check only. The same policy/seed was invoked via
    # infer_step for Core and infer_chunk for Lockstep, in separate processes.
    core = {r['episode_id']: r for r in core_rows}
    for r in pace_rows:
        if r.get('track') == 'lockstep' and r['episode_id'] in core:
            ref = core[r['episode_id']]
            for key in ('executed_actions_sha256', 'terminal_state_sha256', 'score'):
                require(r[key] == ref[key], f'Core vs Lockstep: {key}')


def frozen_card(mid):
    index = read(OLD / 'multimodel_audit_manifest.json')
    require(index['manifest_vla_diag_core_v1_sha256'] == MANIFEST_HASH and
            tuple(index['models_completed']) == BASE, 'Historical manifest')
    card = read(OLD / f'diagnostic_card_{mid}.json')
    require(card['card_sha256'] == index['per_model_provenance'][mid]['card_sha256'] ==
            dc.canonical_json_sha256({k: v for k, v in card.items() if k != 'card_sha256'}), 'Old card checksum')
    return card


def rebuild(mid, root, core, pace, *, partial=False):
    payload = contracts()
    contract = payload['models'][mid]
    gp = root / f'gate03_{mid}.json'
    gate = read(gp)
    validate_gate(mid, gate)
    if mid in NATIVE:
        require(sha(gp) == sha(HERE / 'aligned' / gp.name), 'Not the accepted step 08 gate')
    expected = applicable(core, contract)
    if mid in BASE:
        recorded = frozen_card(mid)
        contract['nc_verified'] = recorded['interface_contract']['nc_verified']
        prov = recorded['provenance']
        hw = recorded['pace']['hardware_and_deployment']
        rows, tracks = legacy_rows(root, mid, expected, pace)
        require(prov['gate03_passed'] is True and prov['manifest_vla_diag_core_v1_sha256'] == MANIFEST_HASH,
                'Archived provenance')
        require(prov['n_evaluated_episodes'] == prov['cpu_subprocess_replays_passed'] ==
                prov['cpu_subprocess_replays_total'] == len(rows), 'Old Core count')
    else:
        require(len(expected) == 560, 'Extension applicability')
        rows = read_shards(root, mid, core, False, sha(gp), partial=partial)
        tracks = read_shards(root, mid, pace, True, sha(gp), partial=partial)
        check_handover(rows, tracks)
        if partial:
            return {'core_cpu_exact': len(rows), 'pace_cpu_exact': len(tracks)}
        prov = dict(manifest_vla_diag_core_v1_sha256=MANIFEST_HASH, gate03_sha256=sha(gp), gate03_passed=True,
                    checkpoint_public_id=contract['checkpoint_id'], checkpoint_revision=gate['revision'],
                    declared_replan_horizon=contract['native_replan_horizon'], gpu_hardware=gate['gpu_name'],
                    cpu_subprocess_replays_total=len(rows), cpu_subprocess_replays_passed=len(rows),
                    pace_cpu_terminal_state_exact=len(tracks), n_evaluated_episodes=len(rows),
                    registration='4877bf5 + cd5daf0', device_binding='EGL_CUDA_DEVICE_NV')
        # This local copy does not change the frozen TBD 16/16 declaration.
        contract['native_replan_horizon'] = gate['replan_horizon']
        hw = dict(gpu_model=GPU, deployment_boundary='Local socketpair; same GPU for EGL and inference',
                  native_chunk_size=gate['native_chunk_size'], replan_horizon=gate['replan_horizon'], control_hz=20)
    rows.sort(key=lambda r: r['episode_id'])
    groups = {key: [r for r in tracks if r['track'] == key] for key in TRACKS}
    summary = aggregate_pace_tracks(groups, hardware_disclosure=hw)
    card = dc.build_diagnostic_card(mid, rows, contracts_payload=payload, pace_summary=summary, provenance=prov)
    if mid in BASE:
        diff = [k for k in recorded if card[k] != recorded[k]]
        require(not diff, f'{mid}: archived card mismatch: {diff}')
    # A ternary score vector in frozen ID order. No images, instructions, actions or private paths.
    def bits(data, order):
        by_id = {r['episode_id']: str(int(r['score']['strict'])) for r in data}
        return ''.join(by_id.get(e['episode_id'], '-') for e in order)
    ledger = dict(card_sha256=card['card_sha256'], gate_sha256=sha(gp), gate_device_label=gate['gpu_name'],
                  core=bits(rows, core), tracks={k: bits(v, pace) for k, v in groups.items()})
    return card, ledger


def decode(mid, card, record, core, pace):
    """Recompute denominators, source-clustered strict intervals and paired counts without a GPU."""
    require(card['model_id'] == mid and record['card_sha256'] == card['card_sha256'] ==
            dc.canonical_json_sha256({k: v for k, v in card.items() if k != 'card_sha256'}), f'{mid}: card')
    contract = contracts()['models'][mid]
    expected = {e['episode_id'] for e in applicable(core, contract)}
    require(len(record['core']) == len(core) and set(record['tracks']) == set(TRACKS), 'Ledger shape')
    rows = []
    for e, b in zip(core, record['core']):
        if e['episode_id'] not in expected:
            require(b == '-', 'NC scored as zero or success')
            continue
        require(b in '01', 'Missing eligible episode')
        rows.append(dict(e, score={'strict': int(b)}))
    for probe, entry in card['probes'].items():
        subset = [r for r in rows if r['probe'] == probe]
        require(entry['n_episodes'] == len(subset) and
                (entry['k_strict'] == sum(r['score']['strict'] for r in subset) if subset else entry['status'] == 'NC'),
                f'{mid}: {probe} count')
    for dim, probes in dc.DIMENSION_PROBES.items():
        subset = [r for r in rows if r['probe'] in probes]
        entry = card['dimensions'][dim]
        if not subset:
            require(entry['status'] == 'NC' and not entry['n_episodes'], f'{mid}: NC dimension')
            continue
        stat = dc.task_clustered_bootstrap_ci(subset, lambda r: r['score']['strict'], seed=20261222 + 101)
        require(entry['k_strict'] == sum(r['score']['strict'] for r in subset) and
                entry['n_episodes'] == len(subset) and stat['ci95'] == entry['ci95'] and
                stat['point'] == entry['strict_sr'], f'{mid}: {dim} interval')
    for track, key in zip(TRACKS, SR_KEYS):
        v = record['tracks'][track]
        require(len(v) == len(pace) == card['pace']['n_paired_episodes_per_track'] and set(v) <= set('01')
                and round(v.count('1')/len(v), 6) == card['pace'][key], f'{mid}: {track}')
    lock = record['tracks']['lockstep']
    rt = record['tracks']['pace_budgeted_realtime']
    paired = [dict(e, delta=int(b)-int(a)) for e, a, b in zip(pace, lock, rt)]
    delta = dc.task_clustered_bootstrap_ci(paired, lambda r: r['delta'])
    return rows, dict(n=len(paired), lockstep=lock.count('1'), realtime=rt.count('1'),
                      lost=sum(r['delta'] < 0 for r in paired), gained=sum(r['delta'] > 0 for r in paired),
                      paired_delta=delta['point'], ci95=delta['ci95'], source_tasks=delta['n_tasks'])


def matched_context(records):
    """Descriptive slices of the two extensions; no new trials or pooling across probes."""
    core, pace = specs()
    def compare(pairs):
        return dict(n=len(pairs), control=sum(a for a, b in pairs), intervention=sum(b for a, b in pairs),
                    lost=sum(a > b for a, b in pairs), gained=sum(a < b for a, b in pairs))

    result = {}
    for mid in SHARDS:
        rec = records[mid]
        outcomes = {e['episode_id']: int(b) for e, b in zip(core, rec['core'])}
        clean = {e['pair_group_id']: outcomes[e['episode_id']] for e in core if e['probe'] == 's0'}
        wrist = [(clean[e['pair_group_id']], outcomes[e['episode_id']]) for e in core
                 if e['probe'] == 'C4b_wrist_blackout']
        lock, rt = rec['tracks']['lockstep'], rec['tracks']['pace_budgeted_realtime']
        require(all(outcomes[e['episode_id']] == int(v) for e, v in zip(pace, lock)), 'Core vs Lockstep strict')
        slices = {p: compare([(int(a), int(b)) for e, a, b in zip(pace, lock, rt) if e['probe'] == p])
                  for p in ('s0', 'C3a_displacement')}
        result[mid] = dict(lockstep_to_pace=slices, matched_clean_to_wrist_blackout=compare(wrist))
    return result


def summary(cards, records):
    core, pace = specs()
    all_rows, paired = {}, {}
    for mid, card in cards.items():
        all_rows[mid], paired[mid] = decode(mid, card, records[mid], core, pace)
    require(sum(len(all_rows[m]) for m in BASE) == 4135, 'Historical denominator')
    if len(cards) > len(BASE):
        historical = read(HERE / 'historical/ledger.json')['models']
        require(all(records[m] == historical[m] for m in BASE), 'Historical paired IDs or labels changed')
    stability = dc.compute_rank_stability({m: all_rows[m] for m in BASE}, contracts())
    require(stability == read(OLD / 'rank_stability_audit.json'), 'Historical rank drift')
    return {'core_n': sum(map(len, all_rows.values())), 'pace_n': len(cards)*len(pace)*4,
            'pace_paired': paired, 'rank_stability': dc.compute_rank_stability(all_rows, contracts())}


def render(out, cards, audit):
    from aggregate_cards_and_pace import render_figure5_pace_svg
    # Give count ties the same deterministic key order before and after JSON export.
    cards = {mid: json.loads(json.dumps(card, sort_keys=True)) for mid, card in cards.items()}
    dc.export_multidim_tables(list(cards.values()), out)
    dc.render_diagnostic_cards_svg(list(cards.values()), out / 'diagnostic_cards_overview.svg')
    points = [dict(c['pace'], display_name=c['display_name']) for c in cards.values()]
    render_figure5_pace_svg(points, out / 'figure5_stage7_pace_tradeoff.svg')
    text = ['# Stage 7 extension: 39 paired conditions on eight source tasks (20 Hz)', '',
            '| Policy | Lock | 100 ms | 250 ms | Pace | Lost / gained | Δ pp [95% CI] | P50 / P95 ms | RTF | Starved |',
            '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for mid, card in cards.items():
        p = card['pace']
        a = audit['pace_paired'][mid]
        lo, hi = a['ci95']
        text.append(f"| {card['display_name']} | {a['lockstep']}/39 | {round(39*p['synthetic_100ms_sr'])}/39 | "
                    f"{round(39*p['synthetic_250ms_sr'])}/39 | {a['realtime']}/39 | {a['lost']} / {a['gained']} | "
                    f"{100*a['paired_delta']:+.1f} [{100*lo:+.1f}, {100*hi:+.1f}] | "
                    f"{p['latency_p50_ms']:.1f} / {p['latency_p95_ms']:.1f} | {p['rtf']:.2f} | "
                    f"{100*p['queue_starvation_rate']:.1f}% |")
    text += ['', 'Δ = Pace − Lockstep. Percentile intervals resample source tasks within each suite '
             '(10,000 draws; eight clusters, not 39 independent tasks). Lost/gained counts use matched IDs.', '',
             'Latency pools synchronized replans in Lockstep and Pace. RTF = inference time / simulated duration '
             'on Pace. This is a physical-step budget simulation, not a real robot.', '',
             'The first eight policies use the archived evaluation. Their render/compute co-location was not '
             'independently verified. The two historical JAX workers reported only `CUDA_GPU` at Gate 0.3; '
             'the RTX 4090 label is from the original run disclosure. Do not infer hardware-independent speedups.', '',
             'TBD-VLA executes 12 of 16 steps per replan (16 declared). MolmoAct2-LIBERO executes 10 of 10. '
             'The separate tool-agent result is not a native policy or an eleventh Core model.']
    (out / 'table2_stage7_pace_closed_loop.md').write_bytes(('\n'.join(text)+'\n').encode())


def extension_root(step, mid):
    return step / ('codex-024-b3-' + mid.replace('_libero', ''))


def private(baseline, step=None, *, partial=False, out=None):
    core, pace = specs()
    if partial:
        return {mid: rebuild(mid, extension_root(step, mid), core, pace, partial=True) for mid in SHARDS}
    cards, records = {}, {}
    for mid in (*BASE, *(SHARDS if step else ())):
        root = baseline if mid in BASE else extension_root(step, mid)
        cards[mid], records[mid] = rebuild(mid, root, core, pace)
    audit = summary(cards, records)
    if out:
        # A new export directory only. Never patch the eight-model archive in place.
        out.mkdir(parents=True, exist_ok=False)
        if step:
            for mid in SHARDS:
                write(out / f'diagnostic_card_{mid}.json', cards[mid])
                (out / f'gate03_{mid}.json').write_bytes((extension_root(step, mid) / f'gate03_{mid}.json').read_bytes())
            render(out, cards, audit)
            write(out / 'matched_context.json', matched_context(records))
        write(out / 'ledger.json', {'manifest_sha256': MANIFEST_HASH, 'models': records})
        write(out / 'audit.json', dict(audit, ledger_sha256=sha(out / 'ledger.json')))
    return audit


def verify(out, *, historical=False):
    ledger = read(out / 'ledger.json')
    mids = BASE if historical else (*BASE, *SHARDS)
    require(ledger['manifest_sha256'] == MANIFEST_HASH and set(ledger['models']) == set(mids), 'Cohort')
    cards = {m: frozen_card(m) for m in BASE}
    if not historical:
        for mid in SHARDS:
            gp = out / f'gate03_{mid}.json'
            gate = read(gp)
            validate_gate(mid, gate)
            cards[mid] = card = read(out / f'diagnostic_card_{mid}.json')
            require(card['provenance']['gate03_sha256'] == ledger['models'][mid]['gate_sha256'] == sha(gp)
                    == sha(HERE / 'aligned' / gp.name)
                    and card['interface_contract']['native_replan_horizon'] == gate['replan_horizon']
                    and card['provenance']['cpu_subprocess_replays_passed'] == 560
                    and card['provenance']['pace_cpu_terminal_state_exact'] == 156, 'Extension provenance')
    audit = summary(cards, ledger['models'])
    require(dict(audit, ledger_sha256=sha(out / 'ledger.json')) == read(out / 'audit.json'), 'Summary mismatch')
    if not historical:
        require(matched_context(ledger['models']) == read(out / 'matched_context.json'), 'Pair slices')
        with tempfile.TemporaryDirectory() as tmp:
            render(Path(tmp), cards, audit)
            for f in Path(tmp).iterdir():
                require(sha(f) == sha(out / f.name), f'Output changed: {f.name}')
    return audit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline', type=Path, help='Private original eight-model directory')
    p.add_argument('--step08', type=Path, help='Private step08 parent, never a pilot directory')
    p.add_argument('--progress', action='store_true', help='Check incomplete extension rows; never publish scores')
    p.add_argument('--export', type=Path, help='Write a NEW directory after full checks only')
    p.add_argument('--verify', type=Path, help='Check a public export')
    p.add_argument('--historical', action='store_true', help='Explicitly request the eight-model audit only')
    a = p.parse_args()
    if a.progress and a.step08 and not (a.export or a.baseline or a.verify or a.historical):
        result = private(None, a.step08, partial=True)
    elif a.verify and not (a.baseline or a.step08 or a.export or a.progress):
        result = verify(a.verify, historical=a.historical)
    elif a.baseline and not (a.progress or a.verify) and bool(a.step08) != a.historical:
        result = private(a.baseline, a.step08, out=a.export)
        if a.export:
            verify(a.export, historical=a.historical)
    else:
        p.error('Use --progress --step08 DIR, --verify DIR [--historical], or --baseline DIR (--step08 DIR | --historical) [--export NEW]')
    print(json.dumps({k: v for k, v in result.items() if k != 'rank_stability'}, indent=2))


if __name__ == '__main__':
    main()
