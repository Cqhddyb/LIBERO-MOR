"""024-style pose tool: distinguish a cheaper episode from a faster call.

Reads a previously verified, digest-bound pair ledger. Never infers a goal,
round-trip delay, clock speedup or gripper motion from a tool acknowledgment.
"""
import argparse
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_joint_stress import schedule, IDENTITY, LOCK, LIVE, require, unique, pin

DEFAULT = Path(__file__).resolve().parents[1]/'experiments/shared/codex-024-rua/pairs.json'
PUBLIC = '567473b7f1adaf3c9b1b73c03443cd2f4c6bbf447eee1a93ac1064fc72f2b816'
COUNTS = {'accepted_moves','rejected','stop','hold_ticks','tool_ticks','delay_ticks','motion_ticks',
          'unique_responses','adjacent_repeats'}
BLOCK, TICK_US = 20, 50000


def microseconds(ms):
    require(type(ms) in (float,int) and 0 < ms < 1e12 and math.isfinite(ms),'invalid worker interval')
    us = Decimal(str(ms))*1000
    require(us==int(us),'expected milliseconds rounded to three decimals')
    return int(us)


def wait_range(us):
    # Recorded ms are rounded. Work in half-microseconds. The soft cap is
    # 50 ticks and the first tick of service is not charged as a delay.
    def delay(u2):
        return min(49,max(0,(u2-1)//(2*TICK_US)))
    return delay(2*us-1),delay(2*us+1)


def check_wait(track,calls,horizon,charged):
    remaining = horizon-BLOCK*(len(calls)-1)
    require(remaining>0 and 0<=charged<=remaining,'cannot issue final call')
    if track==LOCK:
        require(charged==0,'wait in Lockstep')
        return
    require(track==LIVE,'unknown track')
    # Every nonfinal request received its full block. A final wait can
    # consume the last tick. Bounds check compatibility, not raw timing.
    *before,last = [wait_range(t) for t in calls]
    lo = sum(b[0] for b in before)
    hi = min(remaining-1,sum(b[1] for b in before))
    require(lo<=hi and min(remaining,lo+last[0])<=charged<=min(remaining,hi+last[1]),'impossible charged wait')


def delivery(c,n,horizon):
    """Classify accepted MOVEs, not STOPs or rejections, without guessing call order."""
    require(set(c)==COUNTS and all(type(x) is int and x>=0 for x in c.values()),'count fields')
    accepted,rejected,stop = c['accepted_moves'],c['rejected'],c['stop']
    tool,hold,wait = c['tool_ticks'],c['hold_ticks'],c['delay_ticks']
    require(n>0 and stop<=1 and accepted+rejected+stop==n and 0<c['unique_responses']<=n and
            c['adjacent_repeats']<=n-c['unique_responses'] and
            (c['unique_responses']!=1 or c['adjacent_repeats']==n-1),'call inventory')
    require(tool+hold+wait==horizon and c['motion_ticks']<=tool,'time or motion conservation')
    last = horizon-wait-(n-1)*BLOCK
    lost = BLOCK*accepted-tool
    require(last>=0 and lost>=0,'negative residual')
    if stop:
        # STOP must be last and holds the entire remaining budget.
        require(lost==0 and hold==BLOCK*rejected+last,'STOP cannot truncate previous MOVEs')
    else:
        require(last<=BLOCK,'unknown tool duration')
        require((lost==BLOCK-last and accepted>0 and hold==BLOCK*rejected) or
                (lost==0 and rejected>0 and hold==BLOCK*(rejected-1)+last),'inconsistent final block')
    return dict(full=accepted-int(lost>0),partial=int(0<lost<BLOCK),zero=int(lost==BLOCK),missing_ticks=lost)


def episode(row, horizon):
    require(set(row)=={'episode_id','track','counts','strict','grasped','cpu','handover','terminal',
                       'actions_sha256','calls_sha256','latency_ms','wall_ms'}, 'unexpected episode schema')
    require(type(row['strict']) is bool and type(row['grasped']) is bool and
            all(re.fullmatch('[0-9a-f]{64}',row[k]) for k in ('handover','terminal','actions_sha256','calls_sha256')),
            'outcome or digest missing')
    require(set(row['cpu'])=={'passed','handover_match','score_match','terminal_state_exact'} and
            all(v is True for v in row['cpu'].values()),'unverified replay')
    ms,c = row['latency_ms'],row['counts']
    require(type(ms) is list and 0<len(ms)<=(horizon+BLOCK-1)//BLOCK,'call list')
    us = list(map(microseconds,ms))
    worker = microseconds(row['wall_ms'])
    require(2*abs(sum(us)-worker)<=len(us)+1,'rounded call times do not support total')
    moves = delivery(c,len(us),horizon)
    check_wait(row['track'],us,horizon,c['delay_ticks'])
    return dict(strict=int(row['strict']),grasped=int(row['grasped']),calls=len(us),worker_us=worker,
                horizon=horizon,**{k:c[k] for k in sorted(COUNTS-{'unique_responses','adjacent_repeats'})},**moves)


def pairs(doc):
    require(set(doc)=={'rows','agent','manifest_sha256','plan'} and doc['manifest_sha256']==IDENTITY and
            type(doc['plan']) is str and doc['plan'] and type(doc['agent']) is dict and doc['agent'] and
            doc['agent'].get('simulator_imported') is False,'provenance')
    eps = schedule()[0]
    expected = {e['episode_id']:e for e in eps}
    seen,starts = {},{}
    for row in doc['rows']:
        k,t = row['episode_id'],row['track']
        require(k in expected and t in (LOCK,LIVE) and (k,t) not in seen,'unknown or duplicate cell')
        e = expected[k]
        seen[k,t] = episode(row,e['max_steps'])
        require(starts.setdefault(e['pair_group_id'],row['handover'])==row['handover'],'unmatched handover')
    require(len(seen)==78 and len(starts)==24,'incomplete 39-condition pair ledger')
    return [(e,seen[k,LOCK],seen[k,LIVE]) for k,e in expected.items()]


def split(x,y):
    nx,ny = x['calls'],y['calls']
    mx,my = Fraction(x['worker_us'],nx),Fraction(y['worker_us'],ny)
    by_count = (ny-nx)*(mx+my)/2
    by_interval = (my-mx)*(nx+ny)/2
    require(by_count+by_interval==y['worker_us']-x['worker_us'],'decomposition')
    return by_count,by_interval


def group(records):
    def pooled(rows):
        total = Counter()
        for r in rows:
            total.update(r)
        require(total['full']+total['partial']+total['zero']==total['accepted_moves'] and
                total['missing_ticks']+total['tool_ticks']==BLOCK*total['accepted_moves'],'pooled delivery')
        return dict(total,worker_ms_per_call=total['worker_us']/(1000*total['calls']),
                    inference_over_budget=total['worker_us']/(TICK_US*total['horizon']),
                    sim_budget_s=total['horizon']/20,charged_delay_s=total['delay_ticks']/20,
                    episodes_with_truncated_move=sum(r['missing_ticks']>0 for r in rows))
    require(records,'no conditions')
    left,right = (pooled([r[i] for r in records]) for i in (1,2))
    parts = [split(x,y) for _,x,y in records]
    count,latency = map(sum,zip(*parts,strict=True))
    change = right['worker_us']-left['worker_us']
    require(count+latency==change,'pooled change')
    return dict(conditions=len(records),starts=len({e['pair_group_id'] for e,_,_ in records}),
                lockstep=left,pace=right,delta_worker_us=change,
                count_component_us=float(count),mean_component_us=float(latency),
                fewer_calls=sum(y['calls']<x['calls'] for _,x,y in records),
                less_worker_time=sum(y['worker_us']<x['worker_us'] for _,x,y in records),
                less_time_not_faster=sum(y['worker_us']<x['worker_us'] and split(x,y)[1]>=0 for _,x,y in records),
                same_strict=sum(x['strict']==y['strict'] for _,x,y in records))


def build(doc,seal):
    records = pairs(doc)
    def panels(col):
        return {str(v):group([r for r in records if r[0][col]==v]) for v in sorted({e[col] for e,_,_ in records})}
    return dict(schema='pose-tool-move-budget-v1',ledger_sha256=seal,manifest=IDENTITY,actor_commitment=pin(doc['agent']),
                all=group(records),by_probe=panels('probe'),by_task=panels('task_uid'),by_horizon=panels('max_steps'),
                whole_episode_wall_s=None,round_trip_s=None,policy_reruns=0)


def report(path=None,seal=None):
    require((path is None)==(seal is None),'provide both --ledger and an independent --sha256, or neither')
    if path is None:
        path,seal = DEFAULT,PUBLIC
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    require(sha256(raw).hexdigest()==seal,'ledger hash mismatch')
    return build(json.loads(raw,object_pairs_hook=unique),seal)


def text(doc):
    g = doc['all']
    lines = [f"Pose tool: {g['conditions']} paired conditions, {g['starts']} distinct starts. 20 Hz; MOVE = 20 ticks.",
             'Track        Strict  Calls   Mean ms   Worker s    Sim s  Delay s   MOVE full/part/zero   Tool ticks']
    for label in ('lockstep','pace'):
        r = g[label]
        lines.append(f"{label:<12} {r['strict']:>2}/{g['conditions']} {r['calls']:>6} {r['worker_ms_per_call']:>9.3f} "
                     f"{r['worker_us']/1e6:>10.3f} {r['sim_budget_s']:>8.2f} {r['charged_delay_s']:>8.2f} "
                     f"     {r['full']:>4}/{r['partial']}/{r['zero']:<4} {r['tool_ticks']:>16}")
    lines += [f"Worker seconds, Pace - Lockstep: {g['delta_worker_us']/1e6:+.3f} = "
              f"{g['count_component_us']/1e6:+.3f} (call count) + {g['mean_component_us']/1e6:+.3f} (mean cost).",
              f"Less worker time without a faster mean: {g['less_time_not_faster']}/{g['conditions']} conditions.",
              'Worker time excludes IPC and camera service. Episode wall and round-trip times unavailable.']
    return '\n'.join(lines)


def configure(parser):
    parser.add_argument('--ledger',type=Path,help='already audited 024-style pairs.json')
    parser.add_argument('--sha256',help='trusted SHA-256 for that LF ledger')
    parser.add_argument('--text',action='store_true')


def run(args):
    doc = report(args.ledger,args.sha256)
    print(text(doc) if args.text else json.dumps(doc,sort_keys=True,allow_nan=False))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    configure(p)
    run(p.parse_args())
