"""Independent reconstruction of the manuscript from tabular evidence (CPU only)."""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from hashlib import sha256
from io import StringIO
from itertools import combinations, product
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

MODELS = ('openvla_oft', 'pi05', 'univla', 'groot_n1', 'cogact', 'pi0_fast',
          'smolvla', 'intact_zero', 'tbdvla', 'molmoact2_libero')
DIMS = {'Clean': ('s0',), 'C1_Spatial': ('C1_spatial',), 'C2_Language': ('C2_rebind',),
        'C3_Recovery': ('C3a_displacement', 'C3b_grasp_slip'),
        'C4_Sensor': ('C4a_exo_target_occl', 'C4b_wrist_blackout', 'C4c_proprio_offset'),
        'C5_Memory': ('C5a_transient_occl', 'C5b_subgoal_interrupt')}
SUITES = ('libero_spatial', 'libero_object', 'libero_goal', 'libero_10')
PACE_TASKS = {'spatial_00_between_plate_ramekin', 'spatial_03_next_to_cookie_box',
              'object_03_chocolate_pudding', 'object_05_ketchup', 'goal_03_put_bowl_on_plate',
              'goal_06_put_cream_cheese_in_bowl', 'l10_02_mug_microwave_close',
              'l10_07_two_mugs_left_right_plates'}
LOCK, LIVE = 'lockstep', 'pace_budgeted_realtime'
TRACKS = {LOCK: 'lockstep_sr', 'synthetic_100ms': 'synthetic_100ms_sr',
          'synthetic_250ms': 'synthetic_250ms_sr', LIVE: 'pace_budgeted_sr'}
MANIFEST = 'dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84'


def require(test, what):
    if not test:
        raise ValueError(what)


def digest(b):
    return sha256(b).hexdigest()


def encoded(x):
    return (json.dumps(x, indent=2, ensure_ascii=False, sort_keys=True) + '\n').encode()


def rows(b):
    return list(csv.DictReader(StringIO(b.decode())))


def validate_manifest(m):
    episodes = m['episodes']
    require(all(e['suite'] in SUITES and (e['suite'] != 'libero_object' or
                0 <= e['suite_task_index'] < 7) for e in episodes), 'ineligible task')
    actual = digest(json.dumps({k: v for k, v in m.items() if k != 'manifest_sha256'},
                               sort_keys=True, separators=(',', ':')).encode())
    require(actual == m['manifest_sha256'] == MANIFEST and
            m['seal_audit']['sealed_holdout_touched'] is False, 'manifest identity')
    clean = [e for e in episodes if e['probe'] == 's0']
    require(len({e['episode_id'] for e in episodes}) == len(episodes) == 560 and
            len({e['pair_group_id'] for e in clean}) == len(clean) == 100 and
            Counter(e['suite'] for e in clean if not e['init_index']) == dict.fromkeys(SUITES, 5), 'core design')
    for probe, spec in m['per_probe'].items():
        subset = [e for e in episodes if e['probe'] == probe]
        require(len(subset) == spec['episodes_per_model'] == 5 * spec['independent_source_tasks'] and
                set(e['init_index'] for e in subset) == set(range(5)), probe)
    pace = [e for e in episodes if e['task_uid'] in PACE_TASKS and e['init_index'] < 3
            and e['probe'] in ('s0', 'C3a_displacement')]
    require(Counter(e['probe'] for e in pace) == {'s0': 24, 'C3a_displacement': 15} and
            {e['task_uid'] for e in pace} == PACE_TASKS, 'Pace selection')
    return episodes, pace


def historical(data):
    cells = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
    groups = defaultdict(dict)
    for r in rows(data):
        key = int(r['task_id']), int(r['init'])
        require(key in product(range(3, 7), range(10)) and r['cell'] not in groups[key]
                and r['e0_strict'] in ('0', '1'), 'four-cell identity')
        groups[key][r['cell']] = r
    require(len(groups) == 40 and all(set(g) == set(cells) for g in groups.values()), 'incomplete quartet')
    counts = [sum(int(g[c]['e0_strict']) for g in groups.values()) for c in cells]
    signatures = Counter(''.join(g[c]['e0_first_grasp'] for c in cells) for g in groups.values())
    require((sum(counts[:2]), sum(counts[2:]), signatures['ABBA']) == (79, 0, 34), 'historical E0')
    return dict(cells=counts, n_per_cell=len(groups), original=sum(counts[:2]),
                swapped=sum(counts[2:]), abba=signatures['ABBA'])


def interval(pairs, seed):
    # A draw repeats all the initial states and probe rows of each sampled task.
    strata = defaultdict(lambda: defaultdict(list))
    for e, value in pairs:
        strata[e['suite']][e['task_uid']].append(value)
    rng = np.random.default_rng(seed)
    draws = np.zeros((10000, 2), dtype=np.int64)
    for _, group in sorted(strata.items()):
        stats = np.array([(sum(v), len(v)) for _, v in sorted(group.items())])
        index = rng.integers(len(stats), size=(len(draws), len(stats)))
        draws += stats[index].sum(axis=1)
    return [round(float(x), 6) for x in np.quantile(draws[:, 0] / draws[:, 1], [.025, .975])]


def tau(x, y):
    # Ties on either axis contribute no numerator and are omitted from that norm.
    def signs(series):
        return np.sign([series[a]-series[b] for a, b in combinations(sorted(x.keys() & y.keys()), 2)])
    a, b = signs(x), signs(y)
    den = math.sqrt((a @ a) * (b @ b))
    return round(float(a @ b)/den, 6) if den else None


def signature(card, bits):
    entry = card['spatial_language_signatures']
    cells = dict(orig_A='s0', orig_B='C2_rebind', swap_A='C1_spatial', swap_B='C1C2_swapped_B')
    counts = Counter()
    ids = set()
    for q in entry.get('quartets', []):
        group = q['pair_group_id']
        require(group not in ids and all(q['strict_outcomes'][c] == bits[group, p] for c, p in cells.items()),
                'quartet identity or outcome')
        ids.add(group)
        s = ''.join(q['cells'][c] for c in cells)
        label = (s if s in ('ABAB', 'ABBA', 'AABB', 'BBAA', 'AAAA', 'BBBB')
                 else 'no_grasp' if s == 'none'*4 else 'mixed_or_partial')
        require(label == q['signature'], 'signature')
        counts[label] += 1
    require(ids == {g for g, p in bits if p == 'C1C2_swapped_B'} and counts == entry['counts'], 'quartet coverage')
    return dict(counts)


def policy(mid, rec, card, episodes, pace, reference):
    interface = card['interface_contract']
    excluded = set()
    if not interface['uses_language']:
        excluded.update(('C2_rebind', 'C1C2_swapped_B'))
    if not interface['uses_proprio']:
        excluded.add('C4c_proprio_offset')
    if 'robot0_eye_in_hand_image' not in interface['rgb_views']:
        excluded.add('C4b_wrist_blackout')
    require(card['model_id'] == mid and len(rec['core']) == 560, mid + ': core')
    bits, eligible = {}, []
    for e, b in zip(episodes, rec['core']):
        if e['probe'] in excluded:
            require(b == '-', mid + ': NC was scored')
        else:
            require(b in '01', mid + ': missing score')
            bits[e['pair_group_id'], e['probe']] = int(b)
            eligible.append((e, int(b)))
    for name, p in card['probes'].items():
        xs = [b for e, b in eligible if e['probe'] == name]
        require(len(xs) == p['n_episodes'] and (sum(xs) == p['k_strict'] if xs else p['status'] == 'NC'), name)
    dims, scores = {}, {}
    for dim, probes in DIMS.items():
        subset = [(e, b) for e, b in eligible if e['probe'] in probes]
        d = card['dimensions'][dim]
        if not subset:
            require(d['status'] == 'NC' and reference[dim] == 'NC', 'NC dimension')
            dims[dim] = None
            continue
        n, k = len(subset), sum(b for _, b in subset)
        ci = interval(subset, 20261323)
        require((k, n, ci, round(k/n, 6)) == (d['k_strict'], d['n_episodes'], d['ci95'], d['strict_sr'])
                and f'({k}/{n})' in reference[dim], mid + ': ' + dim)
        dims[dim] = dict(k=k, n=n, ci95=ci)
        for drop in ('all', *SUITES):
            left = [b for e, b in subset if e['suite'] != drop]
            if left:
                scores[dim, drop] = sum(left)/len(left)
    tracks, clock = rec['tracks'], card['pace']
    require(set(tracks) == set(TRACKS) and clock['n_paired_episodes_per_track'] == len(pace), 'clock shape')
    k = {}
    for track, key in TRACKS.items():
        v = tracks[track]
        k[track] = v.count('1')
        require(len(v) == len(pace) and set(v) <= set('01') and round(k[track]/len(pace), 6) == clock[key], track)
    diff = [(e, int(b)-int(a)) for e, a, b in zip(pace, tracks[LOCK], tracks[LIVE])]
    delta = (k[LIVE]-k[LOCK])/len(pace)
    require(abs(clock['pace_drop_pp'] + 100*delta) < .01, 'signed delta')
    paired = dict(n=len(pace), source_tasks=len(PACE_TASKS), lockstep=k[LOCK], realtime=k[LIVE],
                  lost=sum(d < 0 for _, d in diff), gained=sum(d > 0 for _, d in diff),
                  paired_delta=round(delta, 6), ci95=interval(diff, 20261222))
    prov = card['provenance']
    require(prov['cpu_subprocess_replays_passed'] == prov['cpu_subprocess_replays_total'] == len(eligible)
            and prov['gate03_passed'] and prov['manifest_vla_diag_core_v1_sha256'] == MANIFEST, 'replay record')
    if mid in MODELS[-2:]:
        require(prov['pace_cpu_terminal_state_exact'] == 156, 'new Pace record')
    context = {}
    if mid in MODELS[-2:]:
        def compare(xy):
            return dict(n=len(xy), control=sum(a for a, _ in xy), intervention=sum(b for _, b in xy),
                        lost=sum(a > b for a, b in xy), gained=sum(a < b for a, b in xy))
        wrist = [(bits[g, 's0'], bits[g, p]) for g, p in bits if p == 'C4b_wrist_blackout']
        slices = defaultdict(list)
        for e, a, b in zip(pace, tracks[LOCK], tracks[LIVE]):
            require(bits[e['pair_group_id'], e['probe']] == int(a), 'Core / Lockstep')
            slices[e['probe']].append((int(a), int(b)))
        context = dict(matched_clean_to_wrist_blackout=compare(wrist),
                       lockstep_to_pace={p: compare(xy) for p, xy in slices.items()})
    ev = card['failure_stage_attribution']['dynamic_slip_recovery_c3b']
    require(ev['strict_complete_all_denominator']['k'] == card['probes']['C3b_grasp_slip']['k_strict'] and
            ev['confirmed_drop']['k'] == ev['regrasp_given_confirmed_drop']['n_confirmed'], 'slip populations')
    return dict(n=len(eligible), dims=dims, tracks=k, paired=paired, clock=clock,
                probes={p: row.get('k_strict') for p, row in card['probes'].items()},
                old_goal=card['probes']['C2_rebind'].get('k_default_shortcut_G_old'),
                signatures=signature(card, bits), context=context,
                funnel=card['failure_stage_attribution'], interface=interface), scores


def native(files, episodes, pace):
    reference = {r['model_id']: r for r in rows(files['core.csv'])}
    ledger, audit = json.loads(files['ledger.json']), json.loads(files['aggregate.json'])
    require(ledger['manifest_sha256'] == MANIFEST and audit['ledger_sha256'] == digest(files['ledger.json'])
            and set(ledger['models']) == set(reference) == set(MODELS), 'ledger binding')
    models, ranks = {}, defaultdict(dict)
    for mid in MODELS:
        card = json.loads(files[f'diagnostic_card_{mid}.json'])
        rec = ledger['models'][mid]
        result, scores = policy(mid, rec, card, episodes, pace, reference[mid])
        require(result['paired'] == audit['pace_paired'][mid], mid + ': paired interval')
        for key, value in scores.items():
            ranks[key][mid] = value
        models[mid] = result
    for dim in DIMS:
        full = ranks[dim, 'all']
        item = audit['rank_stability'][dim]
        order = [dict(model_id=m, strict_sr=round(full[m], 6)) for m in sorted(full, key=lambda m: (-full[m], m))]
        require(order == item['full_ranking'] and len(full) == item['n_ranked_models'] and
                {s: tau(full, ranks[dim, s]) for s in SUITES} == item['leave_one_suite_out_kendall_tau_b'], dim + ': rank')
    require(sum(m['n'] for m in models.values()) == audit['core_n'] == 5255 and
            len(pace)*len(models)*len(TRACKS) == audit['pace_n'] == 1560, 'native denominators')
    require({m: models[m]['context'] for m in MODELS[-2:]} == json.loads(files['slices.json']), 'slices')
    return models, audit['rank_stability']


def classify(files, rule):
    # Run each version from its own directory without the answer file or score tables.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for f in (rule, 'blind_evidence.json'):
            (root/f).write_bytes(files[f])
        subprocess.run([sys.executable, '-I', rule, '--evidence', 'blind_evidence.json', '--output', 'result.json'],
                       cwd=tmp, check=True, stdout=subprocess.PIPE, timeout=60)
        return (root/'result.json').read_bytes()


def calibration(files, manifest):
    commitment, summary = (json.loads(files[f]) for f in ('commitment.json', 'calibration_summary.json'))
    for name, field in [('blind_evidence', 'blind_evidence'), ('unsealed_ground_truth_key', 'ground_truth_key')]:
        require(digest(files[name+'.json']) == commitment[field+'_sha256'] == summary[field+'_sha256'], field)
    data = json.loads(files['blind_evidence.json'])
    require(data['manifest_sha256'] == manifest['spec_sha256'] and
            set(data['calibration_tasks']) <= {e['task_uid'] for e in manifest['episodes']}, 'calibration scope')
    prior, final = (classify(files, f) for f in ('prior_rule.py', 'blind_predict.py'))
    require(final == files['blind_predictions.json'] and digest(final) == summary['predictions_sha256'], 'released predictions')
    preds, earlier = json.loads(final), json.loads(prior)
    require(len({tuple(x) for x in preds['endpoint_sr_dev_centroids'].values()}) == 1, 'clean centroid collision')
    truth = json.loads(files['unsealed_ground_truth_key.json'])['subjects']
    by_id = {s['subject_id']: s for s in data['blind_eval_subjects']}
    require(truth.keys() == by_id.keys() == preds['predictions'].keys() == earlier['predictions'].keys()
            and len(truth) == len(data['blind_eval_subjects']) == 52 and
            Counter(r['init_index'] for r in truth.values()) == dict.fromkeys(range(1, 5), 13), 'calibration IDs')
    dev = data['dev_calibration_subjects']
    require(len(dev) == 12 and all(s['dev_id'].startswith('dev__init0__') for s in dev), 'dev split')
    n = 0
    for s in [r['evidence'] for r in dev] + list(by_id.values()):
        n += sum(p['n_episodes'] for p in s['probes'].values()) + 2*s['pace'].get('n_paired_episodes', 0)
    require(n == commitment['total_episodes_executed'] == 3380, 'calibration trajectories')
    classes = data['single_fault_classes']
    report = {}
    for method, run, field in [('released', preds, 'vla_diag_card'), ('prior', earlier, 'vla_diag_card'),
                               ('endpoint', preds, 'endpoint_sr_baseline')]:
        matrix = Counter()
        multi, abstain = [], []
        for sid, label in truth.items():
            p = run['predictions'][sid][field]
            if label['is_abstention_control']:
                abstain.append(p['status'] == 'insufficient_evidence')
            elif label['is_multi_fault']:
                a, b = set(label['true_faults']), set(p['predicted_faults'])
                multi.append(len(a & b)/len(a | b))
            else:
                matrix[label['fault_key'], p['predicted_label']] += 1
        require(sum(matrix.values()) == 36 and len(multi) == 12 and len(abstain) == 4, 'splits')
        grid = [[matrix[a, b] for b in classes] for a in classes]
        require(all(sum(row) == 4 for row in grid), 'single prediction coverage')
        f1 = [2*grid[i][i]/(sum(grid[i])+sum(col)) for i, col in enumerate(zip(*grid))]
        stats = dict(matrix=grid, correct=sum(r[i] for i, r in enumerate(grid)), macro_f1=round(sum(f1)/len(f1), 6),
                     multi=multi.count(1), jaccard=sum(multi)/12, abstained=sum(abstain),
                     false_alarms=4-matrix['clean_normal', 'clean_normal'])
        if method != 'prior':
            ref = 'endpoint_sr_only_baseline' if method == 'endpoint' else 'vla_diag_card'
            r = summary['single_fault_and_clean_benchmark'][ref]
            require(r['macro_f1'] == stats['macro_f1'] and r['exact_accuracy'] == round(stats['correct']/36, 6)
                    and r['clean_false_alarms'] == stats['false_alarms'] and
                    summary['multi_fault_compound_benchmark'][ref]['mean_jaccard_similarity'] == stats['jaccard'], 'calibration metrics')
        report[method] = stats
    require(report['prior'] == report['released'] and report['released']['correct'] == 36 and
            report['released']['multi'] == 12 and report['released']['abstained'] == 4 and
            report['endpoint']['correct'] == 4, 'sensitivity')
    cm = rows(files['confusion_matrix_9x9.csv'])
    require([[int(r[c]) for c in classes] for r in cm] == report['released']['matrix'], 'matrix')
    samples = json.loads(files['cpu_contact_first_grasp_spotcheck.json'])['samples']
    require(len(samples) == 40 and all(r['cpu_replay_passed'] and r['terminal_state_exact'] and r['score_match']
                                       for r in samples), 'spot replay log')
    report.update(n=n, prior_sha256=digest(prior), cpu=len(samples),
                  eligible_for_lift=sum(r['probe'] in ('s0', 'C1_spatial', 'C2_rebind') for r in samples))
    return report


def repair(files):
    clean = rows(files['clean.csv'])
    raw = [r for r in rows(files['repair.csv']) if r['stratum'] == 'all']
    tests = {(r['arm'], r['probe']): r for r in raw}
    require(len(raw) == len(tests) == 39 and len(clean) == len({r['arm'] for r in clean}) == 13 and
            [r['arm'] for r in clean[:2]] == ['Base_smol', 'R0_ctrl'], 'arm / control identity')
    result = []
    for i, r in enumerate(clean):
        name = r['arm']
        e0, e1, e4 = (tests[name, p] for p in ('E0', 'E1', 'E4-static'))
        require(int(r['overall_n']) == 185 and all(int(x['n']) == 48 for x in (e0, e1, e4)), 'denominator')
        k = int(r['overall_ok'])
        keep = k >= 146 and (k-int(clean[1]['overall_ok']))*100 >= -5*185
        gain = any(int(x['strict']) >= int(tests['R0_ctrl', x['probe']]['strict'])+5 and
                   int(x['strict']) > int(tests['Base_smol', x['probe']]['strict']) for x in (e1, e4))
        dual = i >= 2 and keep and gain
        require(str(keep) == r['clean_gate_pass'] and str(dual) == r['dual_stage9_gate_pass'], name+': gates')
        result.append(dict(arm=name, clean=k, e0=int(e0['strict']), e1=int(e1['strict']),
                           e4=int(e4['strict']), regrasp=int(e4['regrasp']), other=int(e4['other_run3']),
                           retained=keep, gain=gain, dual=dual))
    require(not any(r['dual'] for r in result), 'joint gate')
    return result


def agent(files, pace):
    ledger, desc = json.loads(files['pairs.json']), json.loads(files['commands.json'])
    require(ledger['manifest_sha256'] == MANIFEST and len(ledger['rows']) == 78, 'agent ledger')
    identities = {e['episode_id']: e['max_steps'] for e in pace}
    result = {}
    starts = {}
    for track in (LOCK, LIVE):
        subset = [r for r in ledger['rows'] if r['track'] == track]
        require(len(subset) == len(identities) and {r['episode_id'] for r in subset} == identities.keys(), 'agent IDs')
        for row in subset:
            eid, c = row['episode_id'], row['counts']
            require(starts.setdefault(eid, row['handover']) == row['handover'] and
                    all(row['cpu'][k] for k in ('handover_match', 'terminal_state_exact', 'score_match')) and
                    c['tool_ticks']+c['delay_ticks'] == identities[eid] and
                    len(row['latency_ms']) == c['accepted_moves'] == c['adjacent_repeats']+1, 'agent replay')
        calls = sum(len(r['latency_ms']) for r in subset)
        require(calls == desc['tracks'][track]['close_calls'] and desc['tracks'][track]['open_calls'] == 0,
                'agent command summary')
        result[track] = dict(calls=calls, n=len(subset), strict=sum(r['strict'] for r in subset),
                             grasps=sum(r['grasped'] for r in subset), ticks=sum(identities.values()),
                             waits=sum(r['counts']['delay_ticks'] for r in subset))
    require(not any(x['strict'] or x['grasps'] for x in result.values()), 'agent floor')
    return result


def reconstruct(files):
    manifest = json.loads(files['manifest.json'])
    episodes, pace = validate_manifest(manifest)
    feasibility = json.loads(files['feasibility.json'])
    require(feasibility['audit_passed'] and feasibility['manifest_sha256'] == MANIFEST and
            feasibility['counts']['s0_identity_bit_exact'] == 20 and not feasibility['seal_audit']['sealed_holdout_touched'],
            'feasibility')
    models, ranks = native(files, episodes, pace)
    contact = json.loads(files['contact.json'])
    require(contact['suites'] == dict.fromkeys(SUITES, 10) and contact['replay'] == contact['recorded_contact_match'] == 40
            and contact['paired'] == contact['same_instance'] == 39 and contact['neither'] == 1
            and contact['human_review'] == 'pending', 'independent automated contact summary')
    mol, tbd = models['molmoact2_libero'], models['tbdvla']
    for key in ('confirmed_drop', 'regrasp_given_confirmed_drop'):
        require(mol['funnel']['dynamic_slip_recovery_c3b'][key]['k'] ==
                tbd['funnel']['dynamic_slip_recovery_c3b'][key]['k'], 'reported slip tie')
    require(models['smolvla']['old_goal'] == models['univla']['old_goal'] == 6 and
            models['smolvla']['dims']['C1_Spatial']['k'] == models['univla']['dims']['C1_Spatial']['k'] == 2,
            'clean comparison context')
    require(models['pi05']['paired']['lockstep'] == models['pi0_fast']['paired']['lockstep'] and
            models['openvla_oft']['paired']['lost'] == 0 and models['openvla_oft']['paired']['gained'] == 7 and
            mol['paired']['gained'] == 0 and models['cogact']['probes']['C4a_exo_target_occl'] == 0,
            'paired examples')
    require(digest(files['tool.txt'].rstrip(b'\n')) == json.loads(files['pairs.json'])['agent']['prompt_sha256'], 'agent prompt')
    return dict(contact=contact, historical=historical(files['example.csv']), models=models, ranks=ranks,
                calibration=calibration(files, manifest), repair=repair(files), agent=agent(files, pace),
                feasibility=feasibility['counts'], coverage=manifest['per_probe'])


def bindings(files, generated):
    cards = [f'diagnostic_card_{mid}.json' for mid in MODELS]
    shared = ['manifest.json', 'ledger.json', 'aggregate.json', 'core.csv']+cards
    calibration_inputs = ['commitment.json', 'blind_evidence.json', 'unsealed_ground_truth_key.json',
                          'blind_predict.py', 'prior_rule.py', 'blind_predictions.json', 'calibration_summary.json',
                          'confusion_matrix_9x9.csv', 'cpu_contact_first_grasp_spotcheck.json']
    items = []

    def bind(label, scope, evidence, inputs, outputs):
        items.append(dict(id=label, status='BOUND', scope=scope, verification=evidence,
                          generator='scripts/verify_paper_claims_and_repro.py + scripts/paper_tables.py',
                          inputs={'data/'+x: digest(files[x]) for x in inputs},
                          outputs={k: digest(v) for k, v in generated.items() if (Path(k).stem if k != 'paper/main.tex' else 'main_source') in outputs}))
    bind('Figure 1', '4 tasks x 10 starts x 4 cells', 'E0 outcomes and first-grasp identities',
         ['example.csv'], ['layout','scalars'])
    bind('Figure 2', '100 clean and 40 slip trials', 'Strict scores recomputed; event counts from archived card',
         shared+['feasibility.json'], ['flow'])
    bind('Figure 3', '36 single/normal + 12 double + 4 partial; 12 development',
         'Both rules rerun, commitments and label sets checked; no new independent blind test',
         calibration_inputs, ['confusion','scalars'])
    bind('Figure 4', '25 eligible quartets; 40 rows per applicable channel',
         'First-grasp cells and strict bits, NC excluded', shared, ['signature'])
    bind('Figure 5', '39 IDs per track, 8 task clusters x 10 policies',
         'Paired transitions and stratified intervals recomputed', shared+['slices.json'], ['forest','scalars'])
    bind('Table 1', '5255 eligible Core; 1560 timing outcomes',
         'Episode bits, NC and fractions recomputed', shared, ['main','scalars'])
    bind('Table 2', 'Qualitative comparison, no outcome denominator',
         'Bibliography linkage only; external papers require author review', [], ['main_source','references'])
    bind('Table 3', '2 controls + 11 candidates; 185 clean and 48 per diagnostic start per arm',
         'Joint gates recomputed from aggregate counts; not trajectory replay', ['clean.csv','repair.csv'], ['arms','scalars'])
    bind('Tables 4-5', '6 dimensions; 4 suite omissions; 10000 draws',
         'Stratified cluster intervals and tie-corrected ranks recomputed', shared, ['intervals','stability'])
    bind('Table 6', '80 language, 40 slip and 25 progress trials when applicable',
         'Archived stage counts with denominator checks', shared, ['events'])
    bind('Tables 7-8', '10 x 39 x 4', 'Successes from paired bits; latency, RTF and starvation are card summaries',
         shared+['pace.md'], ['clock','timings'])
    bind('Contact audit', '40 original replay records; separate 4 x 10 sample; 39 with both events',
         'Recorded checks only; no human certification', ['contact.json','cpu_contact_first_grasp_spotcheck.json'], ['scalars'])
    bind('Tool caller', '39 pairs, separate from native policies',
         'Paired statuses, tick and call counts recomputed; command distribution from private-log summary',
         ['pairs.json','commands.json','tool.txt','manifest.json'], ['scalars'])
    return items


def portable(root):
    """Check file integrity, then derive the tables again in memory from the unpacked data."""
    manifest = json.loads((root/'MANIFEST.json').read_bytes())
    entries = {e['path']: e['sha256'] for e in manifest['files']}
    require(len(entries) == len(manifest['files']), 'duplicate package path')
    for name, h in entries.items():
        path = root/name
        require(path.resolve().is_relative_to(root.resolve()) and not path.is_symlink() and path.is_file()
                and digest(path.read_bytes()) == h, 'integrity: '+name)
    data = {Path(k).name: (root/k).read_bytes() for k in entries if k.startswith('data/')}
    sys.path.insert(0, str(root/'scripts'))
    from paper_tables import render
    result = reconstruct(data)
    outputs = render(result)
    for name, b in outputs.items():
        require(name in entries and (root/name).read_bytes() == b, 'rebuilt TeX: '+name)
    claims = bindings(data, {**outputs, 'paper/main.tex': (root/'paper/main.tex').read_bytes(),
                             'paper/references.bib': (root/'paper/references.bib').read_bytes()})
    require(claims == manifest['paper_bindings'] == json.loads((root/'claim_to_artifact.json').read_bytes()), 'claim index')
    require((root/'recomputed.json').read_bytes() == encoded(result), 'reconstructed counts')
    print(f'PASS | {len(claims)} bindings | {len(outputs)} TeX fragments | 5255 Core | 1560 timing | '
          '52 calibration subjects | 13 arms | 39 tool pairs | human review NOT certified')


if __name__ == '__main__':
    portable(Path(__file__).resolve().parents[1])
