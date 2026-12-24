"""Post-hoc calibration: three complete diagnostic source tasks. Standard library only."""
from pathlib import Path
from itertools import combinations
import hashlib
import json
import sys

from joint_events import CELLS, need, summarize, trace

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(SHARED / 'codex-010'))
from endpoint import classify
from report import target_bits, unpack

TASKS = {4: 'cream_cheese', 5: 'ketchup', 6: 'milk'}


def collect(drop, pins):
    paired, out = {}, {}
    for model in (('smol', 'oft') if drop else ('intact', 'smol', 'oft')):
        results = {}
        for task, obj in TASKS.items():
            for i in range(3 if drop else 10):
                folder, suffix = ('codex-011', '-drop') if drop else ('codex-007', '')
                p = SHARED / folder / 'diagnostic' / f'{model}-{task}-{i}{suffix}.json'
                raw = p.read_bytes().replace(b'\r\n', b'\n')
                pins[p.relative_to(SHARED).as_posix()] = hashlib.sha256(raw).hexdigest()
                doc = json.loads(raw)
                need(tuple(r['cell'] for r in doc['rows']) == CELLS, 'quartet')
                expected = f'pick_up_the_{obj}_and_place_it_in_the_basket'
                if drop:
                    need((doc['task'], doc['name'], doc['index']) == (expected, model, i), 'drop source')
                for r in doc['rows']:
                    cell = r['cell']
                    key = (task, i, cell)
                    need(r['seed'] == 60100+task*100+i and key not in results, 'identity')
                    if drop:
                        need(r['cut'] == 130 and r['branch'] == 'drop', 'handoff')
                        handoff = r['checkpoints']
                    else:
                        need((r['source_task'], r['model'], r['init_index']) == (expected, model, i), 'source')
                        need(r['complete'] and r['observed_steps'] == r['horizon'] == 280, 'coverage')
                        handoff = r['handover_hash'], r['input_hashes']
                    binding = r['target'], handoff
                    need(paired.setdefault(key, binding) == binding, 'unmatched handoff')
                    n = 365 if drop else 280
                    result = trace(r['runs'], cell, horizon=n, drop_checkpoints=r.get('checkpoints'))
                    need(result['confirmed_drop'] == drop, 'branch')
                    frames = unpack(r, n)[130 if drop else 0:]
                    endpoint = classify(target_bits(frames, cell))[2]
                    need(result['strict'] == endpoint['clear_10'] and result['lost_strict'] == endpoint['lost_clear'], 'strict parity')
                    if not drop:
                        label = {'target': cell[-1], 'partner': 'B' if cell.endswith('A') else 'A'}.get(result['first'], result['first'])
                        need((r['first_grasp'], r['grasp_t'], r['stable']) == (label, result['first_step'], result['strict']), 'E0 parity')
                    results[key] = result
        need(len(results) == (36 if drop else 120), 'missing cells')
        out[model] = results
    return out


def cross(a, b):
    need(a.keys() == b.keys(), 'pairing')
    failures = [(r, b[k]) for k, r in a.items() if not r['strict'] and not b[k]['strict']]
    return dict(paired=len(a), both_failed=len(failures),
                different_first=sum(r['first'] != s['first'] for r, s in failures),
                different_phase=sum(r['phase'] != s['phase'] for r, s in failures),
                different_first_or_phase=sum((r['first'], r['phase']) != (s['first'], s['phase']) for r, s in failures))


def summarize_set(data):
    def report(d):
        return dict(models={m: summarize(list(rows.values())) for m, rows in d.items()},
                    same_requests={f'{a}_vs_{b}': cross(d[a], d[b]) for a, b in combinations(d, 2)})
    return dict(all=report(data), by_source={str(t): report({m: {k: r for k, r in d.items() if k[0] == t}
                                                               for m, d in data.items()}) for t in TASKS})


def audit():
    need(__debug__, 'reference checks require Python assertions')
    pins = {}
    e0, drop = (collect(branch, pins) for branch in (False, True))
    matched = {}
    for model, cases in drop.items():
        baseline = {k: e0[model][k] for k in cases}
        matched[model] = cross(baseline, cases)
        matched[model].update(e0_strict=sum(r['strict'] for r in baseline.values()),
                              drop_strict=sum(r['strict'] for r in cases.values()))
    return dict(schema='basket-event-development-v1', official=False, source_tasks=list(TASKS),
                files=len(pins), file_set_sha256=hashlib.sha256(json.dumps(pins, sort_keys=True).encode()).hexdigest(),
                E0=summarize_set(e0), confirmed_drop=summarize_set(drop), same_request_different_handoff=matched)


if __name__ == '__main__':
    print(json.dumps(audit(), sort_keys=True, indent=2))
