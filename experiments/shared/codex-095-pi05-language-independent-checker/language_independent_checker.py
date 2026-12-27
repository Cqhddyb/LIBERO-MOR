"""Audit archived first-hit rollouts, never score an unobserved fixed horizon."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
ROOT = SHARED.parents[1]
SOURCE = SHARED / 'vla-diag-v2-robustness/manifest_v2_core.json'
FROZEN = 'ce107f07ee20755d3e05bf27b9b7dcbd066fa3dc6339e11c3067f5fc79f86173'
BATCHES = {
    '063': ('codex-063-v2-pi05-multisuite-full-process', '2026-12-26-5090-15-retry1'),
    '068': ('codex-068-v2-pi05-language-paraphrase', '2026-12-26-H20-96-3-retry5'),
}


def require(ok, error):
    if not ok:
        raise ValueError(error)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def text_hash(path):
    return sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def index(rows):
    out = {r['variant_id']: r for r in rows}
    require(len(rows) == len(out) == 24, 'partial or duplicate evidence')
    return out


def extract(physical):
    """Only export observations from the headless BDDL replay, not provisional labels."""
    require(physical['sealed_holdout_touched'] is False and physical['official_score_imported'] is False,
            'untrusted checker')
    rows = index(physical['rows'])
    return {'results_sha256': physical['source_results_sha256'], 'rows': [
        {**{k: r[k] for k in ('variant_id', 'condition', 'suite', 'task_id', 'trace_steps', 'goal_first',
                              'goal_true_frames', 'terminal_state_exact', 'terminal_state_sha256')},
         'goal_predicates': r['semantics']['goal_predicates'], 'bddl_sha256': r['semantics']['bddl_sha256']}
        for r in rows.values()]}


def require_full_horizon(length, horizon):
    require(type(length) is int and length == horizon and horizon >= 10,
            'incomplete fixed horizon; endpoint outcomes unavailable')


def inputs(batch):
    directory, run = BATCHES[batch]
    root = SHARED / directory
    evidence = root / 'evidence' / run
    selector = next(root.glob('subset*.json'))
    replay = json.loads((evidence / 'cpu_replay.json').read_text())
    require(replay.pop('receipt_sha256') == digest(replay), 'replay digest drift')
    require(replay['source_manifest_sha256'] == FROZEN and replay['manifest_sha256'] == text_hash(selector),
            'selector/source mismatch')
    results = evidence / 'results.jsonl'
    require(text_hash(results) == replay['results_sha256'], 'results mismatch')
    rows = index([json.loads(line) for line in results.read_text().splitlines()])
    return rows, replay, json.loads(selector.read_text())['variant_ids']


def audit(batch, physical, entries):
    rows, replay, selected = inputs(batch)
    checked, parity = index(physical['rows']), index(replay['rows'])
    require(rows.keys() == checked.keys() == parity.keys(), 'checker/replay identity drift')
    require(physical['results_sha256'] == replay['results_sha256'], 'checker source drift')
    require({v for v in rows if not v.startswith('clean:')} == set(selected), 'selector drift')
    clean, perturbed = set(), set()
    output = []
    for vid, row in rows.items():
        check, cpu = checked[vid], parity[vid]
        require(row['execution_valid'] is True and row['manifest_sha256'] == FROZEN, 'invalid result')
        source = entries[row['paired_variant_id']]
        for field in ('suite', 'task_id', 'init_state_id', 'seed_index', 'max_steps'):
            require(row[field] == source[field], 'source drift: ' + field)
        require(row['task_id'] in (0, 1, 2) and row['suite'] in ('libero_10','libero_object','libero_spatial','libero_goal'),
                'outside pilot')
        require(all(row[k] == check[k] for k in ('condition','suite','task_id')), 'checker identity drift')
        require(cpu['condition'] == row['condition'] and cpu['policy_runtime_seed'] == row['policy_seed'], 'pair drift')
        key = (row['suite'], row['task_id'], row['init_state_id'], row['policy_seed'])
        is_clean = row['condition'] == 'clean'
        require(vid == ('clean:' if is_clean else '') + source['variant_id'], 'wrong paired ID')
        (clean if is_clean else perturbed).add(key)
        require(cpu['mismatch'] is False and check['terminal_state_exact'] is True and
                check['terminal_state_sha256'] == row['terminal_state']['sha256'] == cpu['terminal_state']['sha256'],
                'terminal mismatch')
        length = row['episode_length']
        require(length == check['trace_steps'] == cpu['replayed_steps'] == cpu['trace_steps'], 'length mismatch')
        # This audit is specifically about right-censoring at the very first true frame.
        require(0 < length < row['max_steps'] and check['goal_true_frames'] == 1 and
                check['goal_first'] == length, 'not a first-hit-censored trajectory')
        output.append({'variant_id': vid, 'goal_first': length, 'horizon': row['max_steps'],
                       'missing_steps': row['max_steps'] - length, 'trace_sha256': cpu['trace_sha256']})
    require(clean == perturbed and len(clean) == (4 if batch == '063' else 12), 'unpaired observations')
    return {'source_results_sha256': replay['results_sha256'], 'replay_sha256': digest(replay),
            'checker_events_sha256': digest(physical), 'terminal_exact': len(output),
            'censored_at_first_goal': len(output), 'eligible_fixed_horizon': 0,
            'outcomes': dict.fromkeys(('strict','strict20','relaxed','weak_success')),
            'missing_steps': sum(r['missing_steps'] for r in output), 'rows': output}


def build(events):
    require(text_hash(SOURCE) == FROZEN, 'manifest drift')
    entries = {r['variant_id']: r for r in json.loads(SOURCE.read_bytes())['entries']}
    old = json.loads((ROOT / 'artifacts/rua/codex-093/pi05-independent-checker.json').read_bytes())
    return {'experiment': HERE.name, 'source_manifest_sha256': FROZEN, 'model_scores': 0,
            'official_score_imported': False, 'sealed_holdout_touched': False,
            '063': audit('063', extract(old), entries), '068': audit('068', events, entries)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checker-068', type=Path, help='fresh independent CPU replay to compare to archived events')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    observations = HERE / 'language_events.json'
    receipt = HERE / 'censoring.json'
    events = extract(json.loads(args.checker_068.read_bytes())) if args.checker_068 else json.loads(observations.read_bytes())
    result = build(events)
    if args.write:
        for path, body in [(observations, events), (receipt, result)]:
            with path.open('x', encoding='utf-8', newline='\n') as f:
                json.dump(body, f, indent=2, sort_keys=True)
                f.write('\n')
    else:
        require(events == json.loads(observations.read_bytes()) and result == json.loads(receipt.read_bytes()), 'receipt drift')
    print({k: {name: result[k][name] for name in ('terminal_exact','censored_at_first_goal','missing_steps')} for k in BATCHES})
