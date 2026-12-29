"""Recount Atlas tool-agent decisions, matched physical episodes and goal verification. No simulation or inference."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

SHARED = Path(__file__).resolve().parents[1] / 'experiments' / 'shared'
HERE = SHARED / 'codex-101-rua-release-overlap'
sys.path.insert(0, str(SHARED / 'codex-100-rua-atlas-8b-live'))
import card as online
sys.path.insert(0, str(SHARED / 'codex-099-rua-atlas-release-feedback'))
import audit as isolated
from bank_audit import encode, need, sha
from release_forks import inputs, reason, TOOLS

PROTOCOL = 'codex-101-rua-release-overlap-v1'
SIDES = ('normal', 'fault')


def text(path):
    return path.read_bytes().replace(b'\r\n', b'\n')


def compare_side(old, new, meta, reply, both, branch):
    """The condition key alone is insufficient: a different pick can change every input."""
    row = new['row']
    need(row['key'] == sha(encode([online.PROTOCOL, online.PIN, old['key']])) and
         all(row[k] == old[k] for k in ('init', 'goal', 'fault', 'switch')), 'different condition')
    a, b = old['online']['decisions'][2], row['online']['decisions'][2]
    query = new['queries'][2]
    need(meta['arm'] == 'intact' and meta['parent'] == old['key'] and meta['rgb'] == a['rgb'] and
         meta['query'] == a['reply']['query'] == reply['query'] and query['reply'] == b['reply'] and
         not b['reused'], 'unbound query')
    checks = dict(physical=old['physical']['prefixes']['240'] == row['physical']['prefixes']['240'],
                  rgb=a['rgb'] == b['rgb'], prompt=meta['prompt'] == query['prompt'],
                  opening=a['opening'] == b['opening'], packet=meta['query'] == b['reply']['query'])
    same = both and all(checks.values())
    x, y = reply['choice'], b['reply']['choice']
    strict = row['physical']['process']['terminal']['strict']
    eligible = same and row['fault'] and x == y and x in TOOLS
    return dict(checks=checks, exact=same, isolated=x, online=y, strict=strict,
                choice_agrees=(x == y) if same else None,
                branch_agrees=(branch[x]['strict'] == strict) if eligible else None)


def join(old, new, index, inventory):
    need(len(old) == len(new) == 2, 'missing side')
    rows = [r['row'] for r in new]
    before, after = reason(*old), reason(*rows)
    need(inventory['reason'] == before and [inventory[s] for s in SIDES] == [r['key'] for r in old],
         'wrong physical fork')
    for a, b in zip(old, rows, strict=True):
        need(b['key'] == sha(encode([online.PROTOCOL, online.PIN, a['key']])), 'pair identity drift')
    status = ('neither', 'online_only', 'isolated_only', 'both')[2*(before == 'eligible') + (after == 'eligible')]
    item = dict(init=rows[0]['init'], goal=rows[0]['goal'], switch=rows[0]['switch'],
                old_reason=before, online_reason=after, status=status,
                fault_strict=rows[1]['physical']['process']['terminal']['strict'])
    if before == 'eligible':
        need(inventory['matched'] is True, 'unmatched control')
        for side, a, b in zip(SIDES, old, new, strict=True):
            meta, reply = index[a['key']]
            item[side] = compare_side(a, b, meta, reply, status == 'both', inventory['outcomes'])
    return item


def summarize(items):
    counts = Counter(r['status'] for r in items)
    old = [r for r in items if 'fault' in r]
    both = [r for r in old if r['status'] == 'both']
    exact = [r for r in both if r['normal']['exact'] and r['fault']['exact']]
    response = {}
    for side in SIDES:
        eligible = [r[side] for r in both if r[side]['exact']]
        response[side] = dict(exact_of_shared=online.rate(len(eligible), len(both)),
                              choice_agrees=online.rate(sum(r['choice_agrees'] for r in eligible), len(eligible)))
    branches = [r['fault']['branch_agrees'] for r in old if r['fault']['branch_agrees'] is not None]
    recommended = [r for r in old if r['fault']['isolated'] == 'RETRY']
    def category(r):
        if r['online_reason'] != 'eligible':
            return r['online_reason']
        if not r['fault']['exact']:
            return 'different_context'
        if r['fault']['online'] != 'RETRY':
            return 'different_choice'
        return 'same_retry_strict' if r['fault_strict'] else 'same_retry_failed'
    flow = Counter(map(category, recommended))
    return dict(pairs=len(items), eligibility={s:counts[s] for s in ('both','isolated_only','online_only','neither')},
                sides=response, exact_pairs_of_shared=online.rate(len(exact),len(both)),
                both_choices_agree=online.rate(sum(all(r[s]['choice_agrees'] for s in SIDES) for r in exact), len(exact)),
                branch_strict_agrees=online.rate(sum(branches),len(branches)),
                isolated_retry_outcomes=dict(flow), reached_retried_strict=online.rate(flow['same_retry_strict'],len(recommended)))


def recount():
    raw = text(isolated.HERE/'decisions.json')
    ledger = json.loads(raw)
    fixed = isolated.summary(ledger)
    need(encode(fixed)+b'\n' == text(isolated.HERE/'card.json'), '099 card drift')
    actual = online.build(list(online.PANELS))
    need(encode(actual)+b'\n' == text(online.HERE/'card.json'), '100 card drift')
    index = {m['parent']:(m, ledger['calls'][m['identity']]['reply'])
             for m in ledger['inputs'] if m['arm'] == 'intact'}
    need(len(index) == 30, 'incorrect isolated set')
    panels, items, used = {}, [], []
    for name, group in [('development','dev'), ('other_starts','rest')]:
        old, pin = inputs(group)
        payload = (online.HERE/(name+'.json.gz')).read_bytes()
        need(actual['sources'][name] == dict(reference_2b=pin, online_8b=sha(payload)), 'changed input')
        new = json.loads(gzip.decompress(payload))['records']
        inventory = json.loads((isolated.forks.HERE/('release_'+group+'.json')).read_bytes())['inventory']
        need(len(old) == len(new) == 2*len(inventory), 'changed panel')
        part = []
        for i, cell in enumerate(inventory):
            sl = slice(2*i,2*i+2)
            item = join(old[sl], new[sl], index, cell)
            if 'fault' in item:
                used.extend(r['key'] for r in old[sl])
            part.append(item)
        panels[name] = summarize(part)
        items.extend(part)
    need(len(used) == len(index) and set(used) == set(index) and len(items) == 20, 'incomplete join')
    panels['combined'] = summarize(items)
    report = dict(protocol=PROTOCOL, official_aspire=False, added_rollouts=0, added_calls=0,
                  isolated_sha256=sha(raw), online_inputs=actual['sources'], panels=panels, pairs=items)
    return report, fixed, actual


def display(x):
    return f"{x['n']}/{x['d']}" if x['d'] else 'NA (0/0)'


def fairness():
    """Verify each evidence type separately. Some panels share physical trajectories."""
    print('Hybrid fairness | public evidence only; do not add counts or rank agents across panels')
    sys.path.insert(0, str(SHARED / 'codex-131-rua-living-hybrid'))
    import card131
    card131.display(card131.checked_data()[0])

    sys.path.insert(0, str(SHARED / 'codex-142-rua-command-fidelity'))
    import card142
    card142.display(card142.check())

    # These are different transport conditions on the same routes, not more agents.
    sys.path.insert(0, str(SHARED / 'codex-269-rua-precision-feedback'))
    import card269
    card269.display(card269.verify())

    # Paired fixed commands: original and whole-arm modes reuse 252. No new planner calls.
    sys.path.insert(0, str(SHARED / 'codex-268-rua-motion-channel-factorial'))
    import card268
    transport = card268.verify()
    print('Fixed recorded commands | not closed-loop agents | 63 shared starts; strict counts:',
          ', '.join(transport['arms']))
    for source,scales in transport['per_source'].items():
        for scale,group in scales.items():
            metric = group['metrics']['strict']
            count = tuple(metric['ones'][k] for k in transport['arms'])
            cancelled = sum(n for k,n in metric['patterns'].items() if k.startswith('cancel_'))
            print(source,scale,count,'| both vs original',metric['changes']['both'],
                  '| joint-only flips',metric['patterns']['joint_only'],'| cancellations',cancelled)

    # Same original starts as 252 and 268. Return times change, not policy predictions.
    sys.path.insert(0, str(SHARED / 'codex-279-rua-early-return'))
    import card279
    card279.display(card279.verify())
    sys.path.insert(0, str(SHARED / 'codex-280-rua-one-second-grace'))
    import card280
    card280.display(card280.verify())

    sys.path.insert(0, str(SHARED / 'codex-150-rua-live-budget'))
    import card150
    card150.display(card150.check())

    # Same live episodes: distinguish a returned grant from a fully delivered action block.
    sys.path.insert(0, str(SHARED / 'codex-261-rua-grant-delivery'))
    import card261
    card261.display(card261.verified())

    # Injected acknowledgement ambiguity, not another live evaluation or a fault rate.
    sys.path.insert(0, str(SHARED / 'codex-265-rua-inflight-confirmation'))
    import card265
    card265.display(card265.verify())

    sys.path.insert(0, str(SHARED / 'codex-158-rua-terminal-tool-log'))
    import card158
    card158.display(card158.check())

    sys.path.insert(0, str(SHARED / 'codex-159-atlas-workspace-geometry'))
    import card159
    card159.display(card159.check())

    sys.path.insert(0, str(SHARED / 'codex-160-rua-midchunk-handoff'))
    import card160
    card160.display(card160.check())

    sys.path.insert(0, str(SHARED / 'codex-164-rua-intent-format'))
    import card164
    card164.display(card164.check())

    sys.path.insert(0, str(SHARED / 'codex-166-rua-single-label'))
    import card166
    card166.display(card166.check())

    sys.path.insert(0, str(SHARED / 'codex-167-rua-process-card'))
    import card167
    card167.display(card167.checked())

    sys.path.insert(0, str(SHARED / 'codex-168-rua-held-object'))
    import card168
    card168.display(card168.check())

    sys.path.insert(0, str(SHARED / 'codex-169-rua-object-prototypes'))
    import card169
    card169.display(card169.checked())

    sys.path.insert(0, str(SHARED / 'codex-170-rua-name-to-action'))
    import card170
    card170.display(card170.checked())

    sys.path.insert(0, str(SHARED / 'codex-171-rua-handoff-freshness'))
    import card171
    card171.display(card171.checked())

    sys.path.insert(0, str(SHARED / 'codex-173-rua-opening-timestamp'))
    import card173
    card173.display(card173.checked())

    sys.path.insert(0, str(SHARED / 'codex-175-rua-tray-transfer'))
    import card175
    card175.display(card175.check())

    sys.path.insert(0, str(SHARED / 'codex-176-rua-tray-hybrid'))
    import card176
    card176.display(card176.checked())

    sys.path.insert(0, str(SHARED / 'codex-225-rua-judge-target'))
    import ledger225
    for name, panel in ledger225.check('transfer').items():
        z = panel['all']
        print('225 | judge target', name, '| requested support', z['final_supported'], '/', z['n'],
              '| selected-only', z['selected']['proxy_only'], '| missed by initial', z['initial']['final_only'],
              '| false DONE', z['false_done']['n'], '/', z['done'])

    # The same two panels; recompute physical endpoints without trusting agent declarations.
    sys.path.insert(0, str(SHARED / 'codex-263-rua-judge-conformance'))
    import card263
    card263.display(card263.verified())

    # Judge control only. Do not count the two-bin demonstrations as live agent trials.
    sys.path.insert(0, str(SHARED / 'codex-267-atlas-tabletop-witness'))
    import impacts267
    check = impacts267.analyze()
    cells = check['strict_tolerant']
    moved = check['bystander_beyond_limits']
    no_touch = sum(r['direct_robot_ticks']==0 for r in moved)
    print('Two-bin geometry control | NOT agent runs | strict/low-impact (11,10,01,00):',
          tuple(cells.get(k,0) for k in ('11','10','01','00')),
          '| above displacement/tilt limits despite no direct robot contact:',no_touch,'of',len(moved))
    # Same trials as 131 and 176. Whole-family coverage, not new starts.
    sys.path.insert(0, str(SHARED / 'codex-266-rua-update-release-coverage'))
    import card266
    for panel in card266.verified():
        card266.display(panel)

    sys.path.insert(0, str(SHARED / 'codex-227-rua-reply-routing'))
    import route227
    for name, panel in route227.check('transfer')['panels'].items():
        event = panel['release']
        print('227 | offline callback order',name,'| archived calls checked in both orders',panel['recorded_calls'],
              '| different release choices',panel['checks']['release']['changed_pairs'],'/',panel['pairs'],
              '| appropriate both: bound vs positional reversal',event['appropriate'],'vs',
              event['reversed_appropriate'],'/',event['eligible'],'| no new actions')

    sys.path.insert(0, str(SHARED / 'codex-228-rua-crossed-physical'))
    import cross228
    cross228.display(cross228.check('transfer'))

    sys.path.insert(0, str(SHARED / 'codex-229-rua-live-fleet-parity'))
    import card229
    for split in ('pilot', 'transfer'):
        card229.display(card229.verify(split))

    sys.path.insert(0, str(SHARED / 'codex-230-rua-independent-dispatch'))
    import card230
    for split in ('pilot', 'transfer'):
        card230.display(card230.verify(split))

    sys.path.insert(0, str(SHARED / 'codex-248-rua-camera-conformance'))
    import fairness248
    fairness248.display(fairness248.checked())

    sys.path.insert(0, str(SHARED / 'codex-178-rua-equivalent-update'))
    import card178
    card178.display(card178.recount())

    sys.path.insert(0, str(SHARED / 'codex-179-rua-tray-recoverability'))
    import card179
    card179.display(card179.recount())

    sys.path.insert(0, str(SHARED / 'codex-180-rua-tray-opposite-intents'))
    import card180
    card180.display(card180.archived())

    sys.path.insert(0, str(SHARED / 'codex-181-rua-tray-held-object'))
    import card181
    card181.display(card181.check())

    sys.path.insert(0, str(SHARED / 'codex-184-rua-tray-action-routing'))
    import card184
    card184.display(card184.check())

    sys.path.insert(0, str(SHARED / 'codex-185-rua-tray-report-reliance'))
    import card185
    card185.display(card185.check())

    sys.path.insert(0, str(SHARED / 'codex-186-rua-takeover-budget'))
    import card186
    card186.display(card186.check())

    sys.path.insert(0, str(SHARED / 'codex-188-rua-live-learned-handoff'))
    import screened188
    screened188.display(screened188.check())

    sys.path.insert(0, str(SHARED / 'codex-223-rua-budget-parity'))
    import parity223
    for cut,report in parity223.check('full')['by_cut'].items():
        x = report['all']
        print('223 | 188 retrospective command deadlines | cut',cut,'| matched',x['n'],
              '| median absolute gap ms',round(x['median_absolute_gap_ns']/1e6,3),
              '| peak discordant',x['max_disagreement']['pairs'],'| not live timeouts')

    sys.path.insert(0, str(SHARED / 'codex-192-rua-learned-return-check'))
    import card192
    card192.display(card192.check())

    sys.path.insert(0, str(SHARED / 'codex-194-rua-ordered-learned-skills'))
    import card194
    card194.display(card194.check())

    # Same skill records, new judge controls. These are not additional trajectories.
    sys.path.insert(0, str(SHARED / 'codex-271-rua-subgoal-cache'))
    import card271
    card271.display()

    # The same 267/270 controls. Compare by ticket, not by total or only after selection.
    sys.path.insert(0, str(SHARED / 'codex-273-rua-two-target-judge'))
    import card273
    card273.display()

    # Same initial 8B pickups, new post-pick decisions, measured branches only.
    sys.path.insert(0, str(SHARED / 'codex-275-rua-clarify-destination'))
    import card275
    card275.display()

    # Paired header wording only, on the same completed placement grants.
    sys.path.insert(0, str(SHARED / 'codex-276-rua-handback-header'))
    import card276
    card276.display()

    sys.path.insert(0, str(SHARED / 'codex-196-rua-passive-retention-control'))
    import card196
    card196.display(card196.check())

    sys.path.insert(0, str(SHARED / 'codex-197-rua-reoffer-at-return'))
    import screened197
    screened197.display(screened197.check())

    sys.path.insert(0, str(SHARED / 'codex-198-rua-return-action-choice'))
    import compare198
    compare198.actions.display(compare198.actions.check())
    compare198.display(compare198.check())

    sys.path.insert(0, str(SHARED / 'codex-199-rua-crossover-retry'))
    import card199
    card199.display(card199.check())

    sys.path.insert(0, str(SHARED / 'codex-200-rua-three-way-delegation'))
    import compare200
    compare200.actions.display(compare200.actions.check())
    compare200.display(compare200.check())

    sys.path.insert(0, str(SHARED / 'codex-232-rua-conditioned-delegation'))
    import card232
    card232.display(card232.check())

    sys.path.insert(0, str(SHARED / 'codex-235-rua-tool-order-balance'))
    import card235
    card235.display(card235.check())
    card235.display(card235.check(model='8b'))

    sys.path.insert(0, str(SHARED / 'codex-238-rua-takeover-gripper-contract'))
    import card238
    card238.display(card238.check())

    sys.path.insert(0, str(SHARED / 'codex-203-rua-unlabelled-handbacks'))
    import parity203
    parity203.display(parity203.check())

    sys.path.insert(0, str(SHARED / 'codex-204-rua-episode-memory'))
    import card204
    card204.display(card204.check())

    sys.path.insert(0, str(SHARED / 'codex-205-rua-sensor-arrival'))
    import card205
    card205.display(card205.check())

    sys.path.insert(0, str(SHARED / 'codex-206-rua-snapshot-assembly'))
    import card206
    card206.display(card206.check())

    sys.path.insert(0, str(SHARED / 'codex-208-atlas-stove-roundtrip'))
    import card208
    card208.display(card208.check_stop())

    sys.path.insert(0, str(SHARED / 'codex-209-atlas-matched-dial'))
    import card209
    card209.display(card209.check_stop())

    sys.path.insert(0, str(SHARED / 'codex-211-rua-signed-indicator'))
    import card211
    visibility = card211.verify()
    print('210 rejected | 211 paired views after prefix deduplication |',
          {k: visibility['by_prefix'][k]['changed'] for k in ('positive','nonpositive')},
          '| distinct RGB comparisons', visibility['distinct_camera_rgb'])

    sys.path.insert(0, str(SHARED / 'codex-212-rua-state-goal-cross'))
    import card212
    card212.display(card212.check())

    sys.path.insert(0, str(SHARED / 'codex-214-rua-contact-geometry'))
    import card214
    card214.display()

    sys.path.insert(0, str(SHARED / 'codex-215-atlas-policy-contact'))
    import card215
    card215.display()

    sys.path.insert(0, str(SHARED / 'codex-216-rua-revise-slide'))
    import card216
    card216.display()

    sys.path.insert(0, str(SHARED / 'codex-217-rua-instruction-revision'))
    import link217
    link217.display(link217.verified())

    sys.path.insert(0, str(SHARED / 'codex-218-rua-visual-interrupt'))
    import review218
    review218.display()

    sys.path.insert(0, str(SHARED / 'codex-219-rua-rebuild-interrupt'))
    import card219
    card219.display()

    sys.path.insert(0, str(SHARED / 'codex-220-rua-identify-or-act'))
    import card220
    card220.display(card220.check())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fairness', action='store_true', help='only Hybrid decisions, controls, timing and declarations')
    mode.add_argument('--write', action='store_true', help='create a missing 101 report; never overwrite')
    args = parser.parse_args()
    if args.fairness:
        fairness()
        return
    report, fixed, actual = recount()
    path = HERE/'overlap.json'
    if args.write:
        online.write(path, report)
    need(text(path) == encode(report)+b'\n', '101 report drift')
    print('099 | 8B decisions, fixed 2B prefixes; no new physical rollouts')
    for name in isolated.ARMS:
        p = fixed['panels']['combined'][name]
        print(name, '| normal retries', display(online.rate(p['normal']['RETRY'], p['pairs'])),
              '| fault retries', display(online.rate(p['fault']['RETRY'], p['pairs'])),
              '| appropriate both', display(p['both_correct']))
    p = actual['panels']['combined']
    print('100 | Atlas physical trials, one scene; not official ASPIRE or real-time Pace')
    for model in ('reference_2b', 'online_8b'):
        r = p[model]
        print(model, '| correct pick', display(r['all']['correct_pick']), '| normal strict', display(r['normal']['strict']),
              '| fault strict', display(r['fault']['strict']), '| DONE and strict', display(r['all']['declaration']['done_and_strict']),
              '| false DONE / DONE', display(r['all']['declaration']['false_done_among_done']))
        print('  strict', display(r['all']['strict']), '| missed DONE / strict',
              display(r['all']['declaration']['failed_among_strict']), '| appropriate both / release opportunities',
              display(r['correctly_routed_release_pairs']['appropriate_both']))
    cost = p['cost_8b']
    print('8B |', cost['model_calls'], 'calls,', cost['control_steps'], 'steps,', cost['replay_count'], 'replays |',
          'control wall / sim / blocked (s):', *(round(cost[k], 3) for k in
          ('control_wall_s','control_sim_s','control_blocked_s')))
    print('101 | exact release overlap; no new rollouts or calls')
    for name, r in report['panels'].items():
        print(name, r['eligibility'], '| matched pairs', display(r['exact_pairs_of_shared']),
              '| both choices reproduced', display(r['both_choices_agree']),
              '| reached, retried and strict / isolated retry', display(r['reached_retried_strict']))

    sys.path.insert(0, str(SHARED / 'codex-102-rua-equivalent-history'))
    from history_card import check
    history = check()
    p = history['panels']['combined']
    print('102 | equivalent final intent, same physical context;',history['fresh_calls'],'new decisions, no rollouts')
    for arm in ('keep','correction'):
        print(arm,'| normal retries',display(online.rate(p[arm]['normal'].get('RETRY',0),p['pairs'])),
              '| fault retries',display(online.rate(p[arm]['fault'].get('RETRY',0),p['pairs'])),
              '| appropriate both',display(p[arm]['both_correct']))

    sys.path.insert(0, str(SHARED / 'codex-104-rua-terminal-goal-check'))
    import terminal_card
    result = terminal_card.check()
    p = result['panels']['combined']
    print('104 | same terminal evidence, different goals;', result['fresh_calls'], 'new questions, no rollouts')
    for name, rows in p['goal_contrasts'].items():
        print(name, '| both correct / flipped checks',display(rows['flipped']['both_correct']),
              '| both correct / unchanged checks',display(rows['unchanged']['both_correct']))
    print('normal vs interrupted | same requested tools', display(p['same_tool_history']),
          '| both correct / flipped checks',display(p['normal_vs_interrupted']['flipped']['both_correct']))

    sys.path.insert(0, str(SHARED / 'codex-107-rua-frozen-feedback-recovery'))
    import card107
    card107.display(card107.check())

    sys.path.insert(0, str(SHARED / 'codex-111-rua-cross-object-practice'))
    import card111
    card111.display(card111.check())

    sys.path.insert(0, str(SHARED / 'codex-112-rua-hybrid-parity'))
    import card112
    card112.display(card112.check())

    sys.path.insert(0, str(SHARED / 'codex-113-rua-comparison-tracks'))
    import tracks113
    tracks = tracks113.check()
    print('113 |', tracks['scopes'], '| policy latency pairs', tracks['policy_latency_pairs'])

    sys.path.insert(0, str(SHARED / 'codex-114-rua-handoff-wording'))
    import card114
    card114.display(card114.check())

    sys.path.insert(0, str(SHARED / 'codex-115-rua-concurrent-handback'))
    import card115
    card115.display(card115.check())

    sys.path.insert(0, str(SHARED / 'codex-116-rua-live-takeover'))
    import card116
    card116.display(card116.checked_data()[0])

    sys.path.insert(0, str(SHARED / 'codex-117-rua-takeover-rescue'))
    import card117
    card117.display(card117.check())

    sys.path.insert(0, str(SHARED / 'codex-118-rua-release-or-retain'))
    import card118
    card118.display(card118.check())

    sys.path.insert(0, str(SHARED / 'codex-119-rua-paired-planners'))
    import card119
    card119.display(card119.check())

    sys.path.insert(0, str(SHARED / 'codex-122-rua-rebuild-interface'))
    import score122
    for name, card in score122.reference_cards().items():
        print('122 |', name, '| single', display(card['single']), '| both orders', display(card['both_orders']),
              '| all four', display(card['all_four']), '| supplied states; not visual grounding')

    sys.path.insert(0, str(SHARED / 'codex-123-rua-visual-switch'))
    import card123
    card123.display(card123.check())

    sys.path.insert(0, str(SHARED / 'codex-124-rua-choice-readout'))
    import card124
    card124.display(card124.check())

    sys.path.insert(0, str(SHARED / 'codex-125-rua-deadline-receipts'))
    import card125
    card125.display(card125.check())

    sys.path.insert(0, str(SHARED / 'codex-126-rua-command-history'))
    import card126
    card126.display(card126.check())

    sys.path.insert(0, str(SHARED / 'codex-128-rua-rgb-prototypes'))
    import card128
    card128.display(card128.check())

    sys.path.insert(0, str(SHARED / 'codex-132-rua-interrupted-rescue'))
    import card132
    card132.display(card132.check())

    sys.path.insert(0, str(SHARED / 'codex-133-rua-pick-word-cross'))
    import card133
    card133.display(card133.check())

    sys.path.insert(0, str(SHARED / 'codex-134-rua-first-view-continuation'))
    import card134
    card134.display(card134.check())

    sys.path.insert(0, str(SHARED / 'codex-136-rua-interactive-tree'))
    import card136
    card136.display(card136.check())

    sys.path.insert(0, str(SHARED / 'codex-137-rua-tree-real-worker'))
    import card137
    card137.display(card137.checked())

    sys.path.insert(0, str(SHARED / 'codex-138-rua-missing-aperture'))
    import card138
    card138.display(card138.check())

    sys.path.insert(0, str(SHARED / 'codex-139-rua-clean-rebuild'))
    import verify139
    rebuilt = verify139.check()
    print('139 | reconstruction receipts only | branches',rebuilt['replays'],
          '| distinct paired views',rebuilt['distinct_camera_pairs'])

    sys.path.insert(0, str(SHARED / 'codex-141-rua-joint-interface'))
    import check141
    for name,report in check141.audited().items():
        print('141 |',name,'| transport fixture or rule, no new inference |',report['accounting'])

    sys.path.insert(0, str(SHARED / 'codex-147-rua-camera-budget'))
    import card147
    card147.display(card147.check())

    sys.path.insert(0, str(SHARED / 'codex-149-rua-declaration-clock'))
    import card149
    card149.display(card149.check())

    sys.path.insert(0, str(SHARED / 'codex-153-rua-terminal-cross'))
    import card153
    card153.display(card153.check())

    sys.path.insert(0, str(SHARED / 'codex-154-rua-report-alignment'))
    import align154
    align154.display(align154.check())

    import vla_diag_rua_fixture as fixture
    checks = fixture.self_check()
    print('157 | synthetic 560-tick command paths', len(checks), '| grants returned',
          sum(x['returned'] for x in checks), '| no model or physics')

    fairness()


if __name__ == '__main__':
    main()
