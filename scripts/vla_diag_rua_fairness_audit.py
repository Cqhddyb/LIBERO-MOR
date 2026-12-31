"""Offline RUA fairness audit: rebuild four disjoint evidence scopes, never a pooled score."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments/shared'
HERE = SHARED/'codex-360-rua-fairness-audit'
BINDING = 'f2084b3ac2f1c43b760d3e7bb9c06f166f6c1df084fab15955ce3e9e50202add'
PLAN = '384f486632544f4396b981a53b42741d06ef4242baf3cc605718b94c2518bca3'
SEAL = '61fc57606b80183c125fd4f09c6ce95c5de108f5cee58492968492276dca7852'
LIVE = SHARED/'codex-150-rua-live-budget'
PAIRS = SHARED/'codex-256-rua-scheduled-outcomes'
ROLES = SHARED/'codex-247-rua-role-camera'
HOSTS = SHARED/'codex-349-rua-concurrent-host'
WIRE = SHARED/'codex-359-rua-aspire-wire'
DEADLINE = 14_000_000_000


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def raw(path):
    data = path.read_bytes()
    return data if path.suffix == '.gz' else data.replace(b'\r\n', b'\n')


def bound(data, expected, label):
    need(sha256(data).hexdigest() == expected, f'input digest drift: {label}')


def check_inputs():
    data = raw(HERE/'inputs.json')
    bound(data, BINDING, 'input registry')
    for name, seal in json.loads(data).items():
        bound(raw(SHARED/name), seal, name)


def reader(script, *args):
    # Separate processes avoid importing one panel's helpers for another one.
    boot = ('import sys,runpy,pathlib; sys.argv=sys.argv[1:]; '
            'sys.path.insert(0,str(pathlib.Path(sys.argv[0]).parent)); '
            'runpy.run_path(sys.argv[0],run_name="__main__")')
    return subprocess.check_output([sys.executable, '-B', '-I', '-c', boot, str(script), *args],
                                   timeout=180, cwd=ROOT).decode('utf8').strip()


def stages(rows):
    """Keep the actual live cutoffs. No labels are assigned to incomplete motions."""
    counts = Counter()
    headroom = {'received': [], 'reply_expired': []}
    for row in rows:
        cost = row['cost']
        checked = cost['strict']
        final = cost['final']
        need(checked is None or type(checked) is bool, 'non-binary strict')
        complete = cost['ticks'] == 280
        need(complete == (checked is not None) == (final is not None) == row['motion_done'], 'endpoint coverage')
        need(row['captures']+row['hits'] == row['requests'] and row['returns'] == row['grants'], 'host identity')
        need(row['first_request'] and row['decision'] in ('RETRACT','RETRY'), 'unobserved choice')
        need(row['terminal_request'] == row['delivered'] == complete, 'terminal image pair')
        need(row['accepted'] == (cost['wall_ns'] < DEADLINE) and
             row['accepted'] == bool(final and final['status'] == 'received'), 'admission')
        counts['scheduled'] += 1
        counts['accepted'] += row['accepted']
        counts['motion_complete'] += complete
        counts['physical_unknown'] += not complete
        counts['physical_strict'] += checked is True
        counts['control_expired'] += not complete
        counts['report_expired'] += complete and not row['accepted']
        counts['strict_without_accepted_answer'] += checked is True and not row['accepted']
        counts['grants'] += row['grants']
        counts['returns'] += row['returns']
        if final:
            slack = DEADLINE-final['control_ns']
            terminal = sum(final[k] for k in ('sensor_ns','other_terminal_ns','reply_interval_ns'))
            need(slack > 0 and final['control_ns'] + terminal == cost['wall_ns'] and
                 (terminal < slack) == row['accepted'], 'terminal debit')
            headroom[final['status']].append(slack)
        if row['accepted']:
            need(row['claims'] == final['choice'] and row['claims'] in ('DONE','FAILED'), 'unparsed answer')
            counts['strict_with_timely_done'] += checked and row['claims'] == 'DONE'
            counts['strict_called_failed'] += checked and row['claims'] == 'FAILED'
            counts['false_done'] += not checked and row['claims'] == 'DONE'
        else:
            need(row['claims'] is None, 'credit for unaccepted answer')
    return dict(counts), {k:dict(n=len(v), range_ns=[min(v), max(v)] if v else None) for k,v in headroom.items()}


def deadline(transfer, projected):
    rows = transfer['rows']
    by_arm = {k:[r for r in rows if r['mode'] == k] for k in ('repeat','cache')}
    need(len(rows) == 16 and len({r['cost']['key'] for r in rows}) == 16, 'changed roster')
    pairs, result = {}, {}
    for arm, data in by_arm.items():
        counts, margin = stages(data)
        result[arm] = dict(counts=counts, remaining_at_motion_end=margin)
        pairs[arm] = {(r['layout'],r['fault']): r for r in data}
    need(set(pairs['repeat']) == set(pairs['cache']) == {(i,f) for i in range(1,5) for f in (False,True)},
         'different layout or release conditions')
    common, admissions = [], Counter()
    for key, a in sorted(pairs['repeat'].items()):
        b = pairs['cache'][key]
        need(a['decision'] == b['decision'], 'recovery changed')
        admissions[f"{int(a['accepted'])}{int(b['accepted'])}"] += 1
        if a['motion_done'] and b['motion_done']:
            need(a['cost']['strict'] == b['cost']['strict'] and a['raw'] == b['raw'], 'not a paired workload')
            common.append((a['cost'],b['cost']))
    need(len(common) == transfer['paired']['same_workload'] == projected['physical_common']['n'], 'pair gate')
    delta = {k:sum(b[k]-a[k] for a,b in common) for k in ('camera_ns','call_ns','wall_ns')}
    delta['other_ns'] = delta['wall_ns']-delta['camera_ns']-delta['call_ns']
    result['same_work'] = dict(n=len(common), strict_each=sum(a['strict'] for a,b in common),
        lower_wall=sum(a['wall_ns']>b['wall_ns'] for a,b in common),
        higher_call_wait=sum(a['call_ns']<b['call_ns'] for a,b in common),
        sum_cache_minus_repeat=delta)
    result['accepted_repeat_then_cache'] = dict(admissions)
    result['deadline_ns'] = DEADLINE
    a,b = (result[k]['counts'] for k in ('repeat','cache'))
    diff = b['physical_strict']-a['physical_strict']
    bounds = [diff-a['physical_unknown'], diff+b['physical_unknown']]
    need(bounds == projected['physical']['net'] and projected['accepted']['gained'] == [admissions['01']]*2,
         'disagrees with 256')
    result['physical_net_count_bounds'] = bounds
    result['newly_accepted'] = projected['newly_accepted']
    return result


def capture(card):
    need(card['split'] == 'transfer' and card['task_score'] is None and card['policy_queries'] == 0,
         'not a fixed-camera panel')
    out = dict(pairs=card['overall']['pairs'], faster=card['overall']['wall_ns']['fanout_lower'],
               median_wall_reduction_pct=card['overall']['wall_ns']['median_reduction_pct'])
    for k,v in card['totals'].items():
        need(v['requests'] == v['captures']+v['hits'] and v['returns'] == v['grants'], 'accounting drift')
        out[k] = {q:v[q] for q in ('requests','captures','published','returns','wall_ns','wait_ns')}
    return out


def concurrency(card):
    need(card['matched'] and card['timing']['concurrent'] and card['score'] is None, 'not a host-only control')
    return dict(host_pairs=len(card['comparison']), matched_states=sum(x['states_compared'] for x in card['comparison']),
                common_ns=card['timing']['common_ns'], returns={k:v['sums']['returned'] for k,v in card['accounting'].items()},
                indistinguishable=card['indistinguishable'])


def audit():
    check_inputs()
    # 256 rebuilds 150 from source, then independently enumerates missing-outcome assignments.
    projection = reader(PAIRS/'project256.py').splitlines()[-1]
    need(projection == reader(PAIRS/'independent256.py').splitlines()[-1] ==
         'b8264fca6910519ae1f9bbfc1bf43d1e208dd6e03019ea913e4030cf885210fa', 'projection drift')
    live = deadline(json.loads(raw(LIVE/'card.json'))['transfer'],
                    json.loads(raw(PAIRS/'transfer-card.json'))['paired'])
    roles = capture(json.loads(reader(ROLES/'card247.py', 'transfer')))
    reader(HOSTS/'audit349.py', '--pin', PLAN, '--seal', SEAL)
    reader(HOSTS/'read349.py', '--seal', SEAL)
    hosts = concurrency(json.loads(raw(HOSTS/'card.json')))
    wire = json.loads(reader(WIRE/'verify359.py'))
    check_inputs()
    return dict(schema='rua-fairness-audit-v1', inputs=BINDING,
                live_deadline_150_via_256=live, role_publication_247=roles,
                concurrent_hosts_349=hosts, scripted_worker_359=wire,
                new_trials=0, new_model_calls=0, pooled_score=None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--save-new', type=Path, help='Save to a new file after all checks')
    args = ap.parse_args()
    result = json.dumps(audit(), indent=2, sort_keys=True, allow_nan=False)+'\n'
    if args.save_new:
        with args.save_new.open('xb') as f:
            f.write(result.encode())
    else:
        need(raw(HERE/'report.json') == result.encode(), 'changed public report')
    print(result, end='')
