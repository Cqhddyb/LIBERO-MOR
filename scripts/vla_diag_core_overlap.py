"""Which Core tasks pass each condition, but never at the same initial slot?

Reads a verified local Core run. Never runs a worker or changes its scores.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parents[1]
SHARED = BASE / 'experiments' / 'shared'
sys.path.insert(0, str(BASE / 'scripts'))
import vla_diag as core
from vla_diag_compare import verified

SCHEMA = 'vla-diag-core-overlap-v1'
MANIFEST_FILE = '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745'
BG, TARGET = 'C4a_exo_bg_ctrl', 'C4a_exo_target_occl'
PANELS = {
    'physical': ('s0', 'C3a_displacement', 'C3b_grasp_slip'),
    'mask_control': ('s0', BG, TARGET),
    'all_sensors': ('s0', BG, TARGET, 'C4b_wrist_blackout', 'C4c_proprio_offset'),
    'occlusion': ('s0', TARGET, 'C5a_transient_occl'),
    'changed_request': ('s0', 'C2_rebind', 'C1_spatial', 'C1C2_swapped_B'),
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def manifest():
    raw = (core.CORE / 'manifest_vla_diag_core_v1.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha256(raw).hexdigest() == MANIFEST_FILE, 'unexpected Core manifest')
    data = json.loads(raw)
    core.check_manifest(data)
    need(data['seal_audit']['sealed_holdout_touched'] is False, 'invalid seal audit')
    return data['episodes']


def index(episodes):
    """Determine structural eligibility before looking at participant outcomes."""
    tasks = defaultdict(lambda: defaultdict(dict))
    groups, ids = {}, set()
    for e in episodes:
        task, i, p = e['task_uid'], e['init_index'], e['probe']
        episode = e['episode_id']
        need(type(i) is int and 0 <= i < 5 and episode not in ids, 'duplicate ID or invalid slot')
        ids.add(episode)
        fixed = (e['suite'], e['suite_task_index'], e['seed'], e['pair_group_id'], e['max_steps'])
        need(groups.setdefault((task, i), fixed) == fixed and i not in tasks[task][p], 'slot mismatch')
        tasks[task][p][i] = episode
    need(len(ids) == 560 and len(tasks) == 20 and len({g[3] for g in groups.values()}) == 100, 'Core size')
    need(all('s0' in probes and all(set(slots) == set(range(5)) for slots in probes.values())
             for probes in tasks.values()), 'partially scheduled probe')
    return tasks


def bounds(hits):
    """Sharp bounds if we forget which of the five slots passed each condition."""
    need(len(hits) >= 2 and all(type(n) is int and 0 <= n <= 5 for n in hits), 'invalid task counts')
    return max(0, sum(hits) - 5 * (len(hits) - 1)), min(hits)


def task_stats(columns):
    need(len(columns) >= 2 and all(type(w) is str and re.fullmatch('[01]{5}', w) for w in columns),
         'expected five strict outcomes per condition')
    hits = [w.count('1') for w in columns]
    low, high = bounds(hits)
    common = ''.join('1' if all(v == '1' for v in row) else '0' for row in zip(*columns, strict=True))
    n = common.count('1')
    need(low <= n <= high, 'joint count outside marginal bounds')
    return dict(columns=columns, hits=hits, common=common, joint=n, lower=low, upper=high)


def summarize(tasks):
    need(bool(tasks), 'no scheduled tasks')
    rows = list(tasks.values())
    k = len(rows[0]['hits'])
    marginal = [sum(t['hits'][i] for t in rows) for i in range(k)]
    joint = sum(t['joint'] for t in rows)
    separate = sum(t['upper'] > 0 for t in rows)
    disjoint = sorted(task for task, t in tasks.items() if t['upper'] and not t['joint'])
    breadth = [sum(t['joint'] >= i for t in rows) for i in range(1, 6)]
    need(joint == sum(breadth) and separate == breadth[0] + len(disjoint), 'task decomposition')
    return dict(tasks=len(rows), slots=5 * len(rows), marginal_strict=marginal,
                joint_strict=joint, joint_given_clean=joint / marginal[0] if marginal[0] else None,
                lower=sum(t['lower'] for t in rows), upper=sum(t['upper'] for t in rows),
                each_condition_somewhere=separate, joint_at_least_1_to_5=breadth,
                no_common_slot_despite_each_passing=disjoint)


def panel(schedule, probes, nc, labels):
    tasks = sorted(task for task, table in schedule.items() if all(p in table for p in probes))
    missing = [p for p in probes if p in nc]
    result = dict(probes=list(probes), scheduled_tasks=tasks, nc=missing, summary=None, by_task=None)
    if not tasks or missing:
        return dict(result, status='NC' if missing else 'no_support')
    table = {}
    for task in tasks:
        columns = [''.join(str(int(labels[schedule[task][p][i]])) for i in range(5)) for p in probes]
        table[task] = task_stats(columns)
    return dict(result, status='evaluated', summary=summarize(table), by_task=table)


def analyze(records, spec, card_sha):
    """Internal projection after verification; never accept model-supplied labels here."""
    need(isinstance(card_sha, str) and re.fullmatch('[a-f0-9]{64}', card_sha), 'missing source commitment')
    episodes = manifest()
    schedule = index(episodes)
    nc = {p for p in {e['probe'] for e in episodes}
          if core.resolve_probe_applicability(p, spec)['status'] == 'NC'}
    expected = {e['episode_id'] for e in episodes if e['probe'] not in nc}
    labels = {}
    for episode, flag in records:
        need(episode in expected and episode not in labels and type(flag) is bool, 'ineligible, duplicate or invalid result')
        labels[episode] = flag
    need(labels.keys() == expected, 'incomplete Core; do not drop or impute a failed record')
    return dict(schema=SCHEMA, manifest=core.MANIFEST_HASH, source_card=card_sha,
                applicable=len(labels), nc=sorted(nc), clean=sum(labels[e['episode_id']] for e in episodes if e['probe']=='s0'),
                panels={key:panel(schedule, probes, nc, labels) for key,probes in PANELS.items()})


def from_verified(card, rows):
    meta = card['provenance']
    need(meta['split'] == 'core' and meta['official'] is False and meta['manifest_sha256'] == core.MANIFEST_HASH,
         'requires a complete Core self-check, not a smoke test')
    spec = core.contract(meta['adapter']['interface'])
    return analyze(((r['episode_id'], r['score']['strict']) for r in rows), spec, card['card_sha256'])


def text(card):
    lines = [f"Core {card['source_card'][:12]}: {card['clean']}/100 clean; {card['applicable']}/560 applicable",
             'Separate runs, matched by task and slot. No simultaneous perturbation or cross-panel total.']
    for key,p in card['panels'].items():
        s = p['summary']
        if s is None:
            lines.append(f"{key}: {p['status']} " + ', '.join(p['nc']))
            continue
        lines.append(f"{key}: {s['joint_strict']}/{s['slots']} shared slots (marginal bounds {s['lower']}..{s['upper']}); "
                     f"tasks: {s['each_condition_somewhere']} pass each somewhere, {s['joint_at_least_1_to_5'][0]} "
                     f"pass all on one slot, out of {s['tasks']}")
        for name in s['no_common_slot_despite_each_passing']:
            lines.append(f"  disjoint {name}: " + ' / '.join(p['by_task'][name]['columns']))
    return '\n'.join(lines)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, required=True, help='existing self-check directory; read only')
    cli.add_argument('--text', action='store_true')
    args = cli.parse_args()
    card = from_verified(*verified(args.out))
    print(text(card) if args.text else json.dumps(card, sort_keys=True, indent=2, allow_nan=False))
