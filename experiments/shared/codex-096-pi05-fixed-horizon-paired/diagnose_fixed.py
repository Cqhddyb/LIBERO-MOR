"""Emit one full-process card per condition; never combine conditions into a rank."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from statistics import median

import numpy as np

from fixed_plan import CHECKPOINT, CONDITIONS, EXPERIMENT, HERE, SUITES, digest, require
from audit_fixed import INDEX, audit
from auditable_verifier import score_episode_events
import full_process_card as card


def time_until(frames, tick):
    if tick is None:
        return None
    end = frames[tick-1]
    wall, sim = end['wall_ns']/1e9, end['sim_s']
    wait = sum(f['wait_ns'] for f in frames[:tick])/1e9
    return dict(tick=tick, wall_s=wall, sim_s=sim, policy_wait_s=wait, wall_minus_sim_s=wall-sim,
                wait_per_sim_s=wait/sim, rtf=sim/wall)


def timing(frames):
    full = time_until(frames, len(frames))
    queries = [f['wait_ns']/1e6 for f in frames if f['query']]
    return dict(available=True, p50_latency_ms=card._quantile(queries, .50),
                p95_latency_ms=card._quantile(queries, .95),
                **{k:full[k] for k in ['wall_s', 'sim_s', 'policy_wait_s', 'rtf']}), full


def contact_cycle(body, contacts, track):
    """Three bilateral ticks on this same movable body; no inference from success."""
    first = transport = release = regrasp = None
    streak = 0
    for i, mask in enumerate(contacts, 1):
        finger = mask.get(body, 0)
        streak = streak + 1 if finger == 3 else 0
        if streak == 3 and first is None:
            first = i
        if first is not None:
            if not finger and release is None:
                release = i
            if release and streak == 3 and regrasp is None:
                regrasp = i
            if transport is None and release is None and finger == 3:
                if np.linalg.norm(np.subtract(track[i], track[first])) >= .02:
                    transport = i
    return dict(first_grasp=first, transport=transport, release=release, regrasp=regrasp)


def physical_metrics(receipt, rule):
    goal = [v == '1' for v in receipt['goals']]
    contacts = [receipt['contacts'].get(str(i), {}) for i in range(1, len(goal)+1)]
    targets, receivers = set(receipt['targets']), set(receipt['receivers'])
    metrics = score_episode_events(goal, contacts, primary_targets=sorted(targets),
                                   allowed_receivers=sorted(receivers))
    w = rule['hold_steps']
    require(w == 10 and rule['no_terminal_target_contact'] is True, 'unexpected weak rule')
    unrelated = {k:v for k,v in receipt['peak_motion'].items() if k not in targets | receivers}
    displaced = sorted(k for k, (m, deg) in unrelated.items() if m > rule['max_peak_m'] or deg > rule['max_peak_deg'])
    touched = sorted(set(unrelated) & set().union(*contacts))
    no_touch = not any(targets.intersection(m) for m in contacts[-w:])
    weak = bool(metrics['goal_maintained'] and no_touch and not displaced)
    events = dict.fromkeys(card.EVENTS)
    eligible = ['terminal_hold', 'recovery']
    if metrics['strict']:
        events['terminal_hold'] = len(goal) - w + 1
    # Recovery = lost a previously achieved goal, then recovered it through
    # the final ten goal ticks. Not evidence of an intentional retry.
    losses = [t for t in range(1, len(goal)) if goal[t-1] and not goal[t]]
    if losses and metrics['goal_maintained']:
        events['recovery'] = 1 + max(i for i, v in enumerate(goal, 1) if not v)
    tracks = receipt['target_xyz']
    # Single movable goal object only. Drawer-only/push tasks do not require a grasp.
    if len(tracks) == 1 and not any(p[2:] == ['main_table_stove_front_region'] for p in receipt['predicates']):
        body, xyz = next(iter(tracks.items()))
        cycle = contact_cycle(body, contacts, xyz)
        eligible.extend(cycle)
        events.update(cycle)
    reasons = []
    if weak:
        if touched:
            reasons.append('benign_collateral')
        if events['recovery']:
            reasons.append('intermediate_failure_recovered')
    metrics.update(weak_success=weak, weak_success_reasons=reasons, unrelated_touched=touched,
                   collateral_over_limit=displaced, no_final_target_contact=no_touch,
                   goal_loss_count=len(losses), events=events, event_eligibility=eligible)
    return metrics


def episode(row, plan_hash, evidence, invalid, rule):
    key = row['id']
    provenance = dict(manifest_sha256=plan_hash, trajectory_sha256=None, checker_sha256=None, replay_sha256=None)
    result = dict(episode_id=key, suite=row['suite'], task_id=str(row['task_id']), condition=row['condition'],
                  split='clean' if row['condition']=='clean' else 'robustness',
                  ood=dict(is_ood=False, axes=[], seen_status='unknown'), status='NC',
                  **dict.fromkeys(card.OUTCOMES), weak_success_reasons=[], events=dict.fromkeys(card.EVENTS),
                  timing=dict(available=False, **dict.fromkeys(card.TIMING_FIELDS)), provenance=provenance)
    audit_detail = dict(pair=row['pair'], event_eligibility=[])
    if row['status'] == 'NC':
        audit_detail['exclusions'] = ['proprio_not_consumed']
        return result, audit_detail
    trace, receipt = evidence[key]
    provenance.update(trajectory_sha256=receipt['trace_sha256'], checker_sha256=receipt['checker_sha256'],
                      replay_sha256=digest(receipt))
    audit_detail.update(prompt=trace['language'], runtime_sha256=trace['runtime_sha256'])
    if key in invalid:
        result['status'] = 'invalid'
        audit_detail['exclusions'] = invalid[key]
        return result, audit_detail
    metrics = physical_metrics(receipt, rule)
    measured, full = timing(trace['frames'])
    result.update(status='scored', timing=measured,
                  **{k:metrics[k] for k in (*card.OUTCOMES, 'weak_success_reasons', 'events')})
    audit_detail.update(metrics, full_horizon=full, first_goal=time_until(trace['frames'], metrics['goal_first']))
    return result, audit_detail


def paired(rows, clean, details, field):
    counts = dict(preserved=0, lost=0, gained=0, failed_both=0)
    members = {}
    for row in rows:
        key = row['episode_id']
        pair = details[key]['pair']
        ref = clean[pair]
        if row['status'] != 'scored' or ref['status'] != 'scored':
            continue
        def flag(obj):
            if field == 'ever_goal':
                return details[obj['episode_id']]['goal_first'] is not None
            return obj[field]
        before, after = flag(ref), flag(row)
        if before is None or after is None:
            continue
        outcome = ('preserved' if after else 'lost') if before else ('gained' if after else 'failed_both')
        counts[outcome] += 1
        members[pair] = outcome
    n = len(members)
    return dict(**counts, n=n, delta_pp=100*(counts['gained']-counts['lost'])/n if n else None, members=members)


def breakdown(rows, details):
    scored = [r for r in rows if r['status']=='scored']
    data = [details[r['episode_id']] for r in scored]
    return dict(slots=len(rows), scored=len(data), ever_goal=sum(d['goal_first'] is not None for d in data),
                ever_strict=sum(d['strict_first'] is not None for d in data),
                strict_lost_by_end=sum(d['endpoint_strict_loss'] is True for d in data),
                hit_without_terminal_strict=sum(d['goal_first'] is not None and not d['strict'] for d in data),
                goal_lost_by_end=sum(d['goal_first'] is not None and not d['goal_maintained'] for d in data),
                other_run3=sum(d['other_run3'] for d in data), collateral_over_limit=sum(bool(d['collateral_over_limit']) for d in data),
                strict_not_weak=sum(d['strict'] and not d['weak_success'] for d in data),
                weak_not_strict=sum(d['weak_success'] and not d['strict'] for d in data),
                **{field:card._outcome_rate(scored, field) for field in card.OUTCOMES})


def make():
    plan, evidence, invalid = audit()
    plan_hash = digest(plan)
    rows, details = [], {}
    for r in plan['rows']:
        result, detail = episode(r, plan_hash, evidence, invalid, plan['weak_rule'])
        rows.append(card.validate_episode(result))
        details[result['episode_id']] = detail
    clean = {details[r['episode_id']]['pair']:r for r in rows if r['condition']=='clean'}
    manifest_keys = sorted({r['suite'] + '::' + r['task_id'] for r in rows})
    cards, summary = {}, {}
    for cond in CONDITIONS:
        group = [r for r in rows if r['condition'] == cond]
        eligible = {e:[r['episode_id'] for r in group if e in details[r['episode_id']]['event_eligibility']]
                    for e in card.EVENTS}
        obj = card.build_card(group, identity=dict(model='pi0.5', backend='OpenPI/JAX', run_id=EXPERIMENT+'::'+cond,
            native_vla_leaderboard=False, sealed_holdout_touched=False, official_aspire_score_claimed=False,
            checkpoint_sha256=CHECKPOINT, plan_sha256=plan_hash), manifest_task_keys=manifest_keys,
            source_artifacts=[dict(path='evidence/index.json', sha256=INDEX)], event_eligibility=eligible,
            evidence=dict(one_initial_state_per_task=True, exploratory=True, lockstep=True,
                          deployment_score=False, training_exposure_known=False))
        card.validate_card(obj)
        cards[cond] = obj
        stats = breakdown(group, details)
        stats['by_suite'] = {s:breakdown([r for r in group if r['suite']==s], details) for s in SUITES}
        if cond != 'clean':
            stats['paired'] = {k:paired(group, clean, details, k) for k in ('ever_goal', *card.OUTCOMES)}
        clocks = [details[r['episode_id']]['full_horizon'] for r in group if r['status']=='scored']
        stats['clock_medians'] = {k:median([t[k] for t in clocks]) if clocks else None for k in
                                  ('wall_s','sim_s','policy_wait_s','wall_minus_sim_s','rtf','wait_per_sim_s')}
        summary[cond] = stats
    return dict(episodes=rows, details=details, cards=cards, conditions=summary,
                status_counts=dict(Counter(r['status'] for r in rows)), plan_sha256=plan_hash)


def markdown(data):
    out = ['# Codex 096 · π0.5 fixed-horizon paired pilot', '',
           '12 source states, one per task. **Not a native ranking or deployment test.** See README for input QC.', '',
           'Slots: ' + ', '.join(f'{k} {v}' for k,v in data['status_counts'].items()) + '.', '',
           '| Condition | Scored / planned | Ever goal | Strict end | Relaxed end | Strict20 / followed | Weak | Strict lost by end / ever strict | Other run3 |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    def ratio(x,y): return f'{x}/{y}' if y else '—'
    def metric(d,k): return ratio(d[k]['numerator'],d[k]['denominator'])
    for name, d in data['conditions'].items():
        n = d['scored']
        fields = [name, f"{n}/{d['slots']}" if n else 'NC × 12', ratio(d['ever_goal'],n),
                  *(metric(d,k) for k in ('strict','relaxed','strict20','weak_success')),
                  ratio(d['strict_lost_by_end'],d['ever_strict']), ratio(d['other_run3'],n)]
        out.append('| ' + ' | '.join(fields) + ' |')
    out += ['', '## Matched strict endpoints', '', 'Only complete eligible pairs. Counts refer to tasks, not steps.', '',
            '| Condition | Pairs | Both succeed | Lost | Gained | Both fail | Δ pp |', '|---|---:|---:|---:|---:|---:|---:|']
    for name, d in data['conditions'].items():
        if 'paired' in d and d['scored']:
            p = d['paired']['strict']
            out.append(f"| {name} | {p['n']} | {p['preserved']} | {p['lost']} | {p['gained']} | {p['failed_both']} | {p['delta_pp']:+.1f} |")
    out += ['', '## Full-run clocks', '', 'Medians over eligible episodes. Wait includes all `predict` calls. '
            'Query P95 is the median of episode-level P95 values for new action chunks only.', '',
            '| Condition | Wall s | Sim s | Wait s | Wall − sim s | Sim / wall | Wait / sim | Query P95 ms |',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name, d in data['conditions'].items():
        if d['scored']:
            clocks = list(d['clock_medians'].values()) + [data['cards'][name]['timing']['p95_latency_ms']['p50']]
            out.append('| ' + name + ' | ' + ' | '.join(f'{v:.3f}' for v in clocks) + ' |')
    out += ['', 'Per-task events, first-goal timing, input exclusions, matched IDs, per-family breakdown and cards: [diagnostics.json](diagnostics.json).',
            'An unchanged prompt is invalid, not robust. Ambiguous edits measure original-goal retention only. '
            'Weak is collateral-sensitive and not guaranteed to contain strict. A missing follow-up is not a failure.']
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write', action='store_true', help='create absent outputs, never overwrite')
    args = ap.parse_args()
    data = make()
    outputs = {'diagnostics.json':json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2)+'\n',
               'metrics.md':markdown(data)}
    for name, value in outputs.items():
        path = HERE/name
        if args.write:
            with path.open('x', encoding='utf-8', newline='\n') as f:
                f.write(value)
        require(path.read_text(encoding='utf-8') == value, 'result drift ' + name)
    print('Verified', len(data['cards']), 'cards:', data['status_counts'])
