"""Validate the private pose-agent ledger or recompute the public 39-pair table offline."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from run_rua import CORE, HERE, TRACKS, select, verify_bridge
from expansion_contract import MANIFEST_HASH


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_files(directory, row, horizon):
    track = row['track']
    raw = (directory / f'{track}.calls.json').read_bytes()
    calls = json.loads(raw)
    actions = np.load(directory / f'{track}.npy', allow_pickle=False)
    require(sha(raw) == row['calls_sha256'] and sha(actions.tobytes()) == row['actions_sha256'], 'Private digest')
    require(actions.shape == (horizon, 7) and np.isfinite(actions).all() and np.abs(actions).max() <= 1, 'Actions')
    counts = row['counts']
    require(len(calls) == len(row['pace_telemetry']['replan_latencies_ms']), 'Calls')
    require(len({c['text'] for c in calls}) == counts['unique_responses'], 'Distinct commands')
    require(sum(x['text'] == y['text'] for x, y in zip(calls, calls[1:])) == counts['adjacent_repeats'], 'Repeats')
    require(sum(c['status'] == 'accepted' for c in calls) == counts['accepted_moves'], 'Accepted moves')
    require(sum(c['status'] == 'stop' for c in calls) == counts['stop'], 'Stops')
    tick = 0
    for i, c in enumerate(calls):
        ms = c['infer_ms']
        require(round(ms, 3) == row['pace_telemetry']['replan_latencies_ms'][i], 'Decision time')
        require(c['step'] == tick + 1 and c['tokens'] <= 32 and len(c['input_sha256']) == 64, 'Call order')
        delay = 0 if track == 'lockstep' else max(0, math.ceil(min(ms, 2500.) / 50.) - 1)
        delay = min(horizon - tick, delay)
        require(c['delay_ticks'] == delay, 'Pace wait')
        span = min(horizon - tick - delay, horizon if c['status'] == 'stop' else 20)
        tool = span if c['status'] == 'accepted' else 0
        require(c['tool_ticks'] == tool and c['hold_ticks'] == span - tool, 'Tool meter')
        hold = delay + c['hold_ticks']
        if hold:
            g = 1 if tick and actions[tick-1, 6] > 0 else -1
            require(not actions[tick:tick+hold, :6].any() and (actions[tick:tick+hold, 6] == g).all(), 'Hold')
        tick += delay + span
    require(tick == horizon, 'Horizon')
    for k in ('tool_ticks', 'hold_ticks', 'delay_ticks'):
        require(sum(c[k] for c in calls) == counts[k], k)
    require(int(np.count_nonzero(np.abs(actions[:, :6]).max(axis=1) > 1e-6)) == counts['motion_ticks'], 'Motion')
    require(round(sum(c['infer_ms'] for c in calls), 3) == row['pace_telemetry']['total_infer_wall_ms'], 'Wall time')


def compact(root, episodes, agent):
    expected = {ep['episode_id'] for ep in episodes}
    require({d.name for d in root.iterdir() if d.is_dir()} == expected, 'Incomplete or extra pair directories')
    rows = []
    for ep in episodes:
        uid = ep['episode_id']
        path = root / uid
        doc = json.loads((path / 'pair.json').read_bytes())
        require(doc['accepted'] and doc['formal_n'] == 1 and doc['episode_id'] == uid and doc['agent'] == agent, uid)
        for row in doc['rows']:
            require(row['episode_id'] == uid and row['track'] in TRACKS, uid)
            check_files(path, row, ep['max_steps'])
            require(row['score']['horizon'] == ep['max_steps'] and row['cpu']['episode_id'] == uid, uid)
            tel = row['pace_telemetry']
            require(tel['mode'] == row['track'] and tel['n_steps'] == ep['max_steps'] and
                    tel['starvation_steps'] == row['counts']['delay_ticks'], 'Telemetry')
            rows.append(dict(episode_id=uid, track=row['track'], counts=row['counts'],
                             strict=row['score']['strict'], grasped=row['score']['grasp_first'] is not None,
                             cpu={k: row['cpu'][k] for k in ('passed', 'handover_match', 'score_match', 'terminal_state_exact')},
                             handover=row['handover'], terminal=row['terminal'], actions_sha256=row['actions_sha256'],
                             calls_sha256=row['calls_sha256'], latency_ms=tel['replan_latencies_ms'], wall_ms=tel['total_infer_wall_ms']))
    return dict(plan='7ff439f', manifest_sha256=MANIFEST_HASH, agent=agent, rows=rows)


def summarize(doc, episodes, agent):
    require(doc['agent'] == agent and doc['manifest_sha256'] == MANIFEST_HASH, 'Provenance')
    by_id = {e['episode_id']: e for e in episodes}
    seen, initial = set(), {}
    totals = {t: Counter() for t in TRACKS}
    latencies = {t: [] for t in TRACKS}
    for row in doc['rows']:
        uid, track = row['episode_id'], row['track']
        require((uid, track) not in seen and uid in by_id and track in TRACKS, 'Duplicate/unknown row')
        seen.add((uid, track))
        require(initial.setdefault(uid, row['handover']) == row['handover'], 'Unpaired initial state')
        require(all(row['cpu'][k] is True for k in ('passed','handover_match','score_match','terminal_state_exact')), 'Replay')
        require(type(row['strict']) is bool, 'Strict outcome')
        c, ms = row['counts'], row['latency_ms']
        require(len(ms) > 0 and all(math.isfinite(x) and x > 0 for x in ms), 'Invalid latency')
        require(abs(sum(ms) - row['wall_ms']) <= .00051 * (1 + len(ms)), 'Wall time')
        require(c['accepted_moves'] + c['stop'] + c['rejected'] == len(ms), 'Call count')
        n = by_id[uid]['max_steps']
        require(c['tool_ticks'] + c['hold_ticks'] + c['delay_ticks'] == n, 'Physics budget')
        require(track != 'lockstep' or c['delay_ticks'] == 0, 'Lockstep wait')
        require(0 <= c['adjacent_repeats'] < len(ms) and 1 <= c['unique_responses'] <= len(ms), 'Repeat count')
        a = totals[track]
        a.update(episodes=1, ticks=n, strict=int(row['strict']), grasped=int(row['grasped']),
                 calls=len(ms), single_response_episodes=int(c['unique_responses'] == 1), wall_ms=row['wall_ms'])
        a.update({k: v for k, v in c.items() if k != 'unique_responses'})
        latencies[track] += ms
    require(seen == {(u, t) for u in by_id for t in TRACKS}, 'Not fully paired')
    summary = dict(plan=doc['plan'], agent=agent, pairs=len(episodes), cpu_exact=len(seen), tracks={})
    for track in TRACKS:
        a, ms = totals[track], latencies[track]
        a['wall_ms'] = round(a['wall_ms'], 3)
        denom = a['calls'] - a['episodes']
        summary['tracks'][track] = dict(**a, strict_sr=round(a['strict']/a['episodes'], 6),
            rtf_inference_over_physics=round(a['wall_ms'] / (a['ticks'] * 50), 6),
            starvation_rate=round(a['delay_ticks']/a['ticks'], 6),
            consecutive_repeat_rate=round(a['adjacent_repeats']/denom, 6) if denom else None,
            latency_p50_ms=round(float(np.percentile(ms, 50)), 3), latency_p95_ms=round(float(np.percentile(ms, 95)), 3),
            over_250ms=sum(x > 250. for x in ms), stutter_rate_250ms=round(sum(x > 250. for x in ms)/len(ms), 6))
    pooled = latencies[TRACKS[0]] + latencies[TRACKS[1]]
    summary['pooled_latency_p95_ms'] = round(float(np.percentile(pooled, 95)), 3)
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--private', type=Path, help='Directory of private formal pairs; export only after full audit')
    p.add_argument('--out', type=Path, default=HERE)
    args = p.parse_args()
    verify_bridge()
    episodes = select(json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes()), False)
    agent = json.loads((HERE / 'smoke.json').read_bytes())['agent']
    ledger, result = args.out/'pairs.json', args.out/'summary.json'
    doc = compact(args.private, episodes, agent) if args.private else json.loads(ledger.read_bytes())
    summary = summarize(doc, episodes, agent)
    data = (json.dumps(doc, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()
    summary['ledger_sha256'] = sha(data)
    if args.private:
        args.out.mkdir(parents=True, exist_ok=True)
        ledger.write_bytes(data)
        result.write_bytes((json.dumps(summary, indent=2, sort_keys=True, allow_nan=False)+'\n').encode())
    else:
        require(summary == json.loads(result.read_bytes()), 'Public summary mismatch')
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
