"""Audit the 6 x 3 dev ledger, not a leaderboard. No simulator or inference needed."""
from collections import Counter
import json
import re

from supervisor import (ARMS, BLOCK, COMMANDS, CORE, HERE, PROMPT_SHA, PROBES, TICKS,
                        require, select_dev)
from expansion_contract import PINS
from diagnostic_card import compute_quartet_signatures


def binding_results(doc):
    """Fixed advancement rule from the registration. A positive result is not a transfer claim."""
    arms = doc['summary']
    success = {k: arms[k]['strict_by_probe'] for k in ARMS}
    unique = [p for p in PROBES[1:] if success['live'][p] and
              not success['expert'][p] and not success['gray'][p]]
    retained = not success['expert']['s0'] or success['live']['s0']
    active = any(arms['live']['tools'][k] for k in ('BACKOFF', 'RELEASE', 'STOP'))
    return dict(unique_intervention_gains=unique, clean_not_lost=retained,
                non_forward_decision=active, eligible_for_separate_proposal=bool(unique and retained and active))


def summarize(doc):
    require(doc['formal_n'] == 0 and doc['track'] == 'development_lockstep', 'Not a dev ledger')
    require(doc['pi']['gpu'] == doc['vlm']['gpu'] == 'NVIDIA GeForce RTX 5090'
            and doc['vlm']['prompt_sha256'] == PROMPT_SHA and doc['vlm']['revision'] == PINS['qwen']['revision']
            and doc['pi']['weights'] == '39d8bd0eb7d4aa4ce9e6642bb28ef9cd966437aabd5a4d2897ca19a73287e573'
            and doc['vlm']['simulator_imported'] is False, 'Model identity')
    eps = select_dev(json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes()))
    rows = {(r['arm'], r['probe']): r for r in doc['rows']}
    require(len(rows) == len(doc['rows']) == 18, 'Dev grid')
    for ep in eps:
        p = ep['probe']
        base = rows['expert', p]
        for arm in ARMS:
            r = rows[arm, p]
            require(r['episode_id'] == r['cpu']['episode_id'] == ep['episode_id'] and r['handover'] == base['handover'],
                    'Unpaired conditions')
            require(r['score']['horizon'] == TICKS and all(r['cpu'][k] is True for k in
                    ('passed', 'score_match', 'handover_match', 'terminal_state_exact')), 'Clock/replay')
            require(r['route'] == dict(renderer='G', expert='C', supervisor='C', same_gpu=True), 'GPU placement')
            require(all(re.fullmatch('[a-f0-9]{64}', r[k]) for k in ('actions_sha256', 'requested_sha256',
                        'calls_sha256', 'terminal', 'handover')), 'Incomplete digest')
            require(type(r['score']['strict']) is bool and 0 <= r['open_ticks'] <= TICKS
                    and 0 <= r['close_ticks'] <= TICKS - r['open_ticks'], 'Invalid score or grip accounting')
            if p == 'C3b_grasp_slip':
                pe = r['probe_events']
                require(pe['c3b_triggered'] >= pe['c3b_confirmed_drop'] >= pe['c3b_regrasp_after_drop']
                        >= pe['c3b_relift_after_drop'], 'Impossible slip event sequence')
            tools, shadow, c = r['tools'], r['shadow'], r['counts']
            require(0 < len(tools) <= TICKS // BLOCK and 'STOP' not in tools[:-1] and
                    (tools[-1] == 'STOP' or len(tools) == TICKS // BLOCK), 'Early stop/budget')
            require(len(shadow) == (len(tools) if arm == 'live' else 0)
                    and set(tools + shadow) <= set(COMMANDS) | {'REJECT'}, 'Unaudited calls')
            require(all(c.get(k, 0) == tools.count(k) for k in COMMANDS + ('REJECT',)) and
                    c['expert_ticks'] == tools.count('ACT') * BLOCK and c['shadow_calls'] == len(shadow) and
                    c['shadow_changes'] == sum(a != b for a, b in zip(tools, shadow)) and
                    c['decisions'] == (0 if arm == 'expert' else len(tools)), 'Tool totals')
            if arm == 'expert':
                require(set(tools) == {'ACT'}, 'Expert overridden')
            if set(tools) == {'ACT'}:
                require(all(r[k] == base[k] for k in ('requested_sha256', 'actions_sha256', 'terminal', 'score',
                                                      'probe_events')), 'Pass-through diverged from control')
    out = {}
    for arm in ARMS:
        group = [rows[arm, p] for p in PROBES]
        require(group[0]['handover'] == group[1]['handover'] != group[2]['handover'] == group[3]['handover'],
                'Expected unchanged scene within each layout and changed scene across layouts')
        require(group[0]['handover'] == group[4]['handover'] == group[5]['handover'], 'C3 handover')
        quartet, = compute_quartet_signatures([dict(ep, probe_events=r['probe_events'], score=r['score'])
                                               for ep, r in zip(eps[:4], group[:4])])['quartets']
        counts = sum((Counter(r['counts']) for r in group), Counter())
        out[arm] = dict(tools={t: counts[t] for t in COMMANDS + ('REJECT',)}, calls=counts['decisions'],
                        same_input_gray_disagreements=counts['shadow_changes'], gray_comparisons=counts['shadow_calls'],
                        strict_by_probe={r['probe']: r['score']['strict'] for r in group},
                        target_touch=sum(r['score']['touch_first'] is not None for r in group),
                        target_grasp=sum(r['score']['grasp_first'] is not None for r in group),
                        same_actions_as_expert=sum(r['actions_sha256'] == rows['expert', r['probe']]['actions_sha256']
                                                   for r in group),
                        gained_vs_expert=[p for p in PROBES if rows[arm, p]['score']['strict']
                                          and not rows['expert', p]['score']['strict']],
                        lost_vs_expert=[p for p in PROBES if not rows[arm, p]['score']['strict']
                                        and rows['expert', p]['score']['strict']],
                        first_grasps=quartet['cells'], signature=quartet['signature'],
                        slip=group[-1]['probe_events'])
    return out


if __name__ == '__main__':
    doc = json.loads((HERE / 'development.json').read_bytes())
    require(summarize(doc) == doc['summary'], 'Summary mismatch')
    print(json.dumps(doc['summary'], indent=2, sort_keys=True))
    print('Advance?', binding_results(doc))
