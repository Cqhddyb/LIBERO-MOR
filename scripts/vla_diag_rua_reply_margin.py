"""Earliest nested timer to cross a common post-handoff deadline. Arithmetic only.

Use one trusted time record per episode (one decision). A callback is *not* a
sum of its own duration, the model exchange and generation. No simulated score.
"""
import argparse
import json
from pathlib import Path

PERIOD = 50_000_000
TIMERS = ('model_ns', 'roundtrip_ns', 'callback_ns')
LAYERS = ('generation', 'exchange', 'callback')


def require(test, message):
    if not test:
        raise ValueError(message)


def budget(row, horizon, handoff, reserve):
    """A response exactly on a tick boundary fits if all reserved ticks remain."""
    require(all(type(t) is int for t in (horizon,handoff,reserve)) and 0<handoff<horizon and
            0<reserve<=horizon-handoff,'invalid window')
    fields = (*TIMERS,'policy_wait_ns','wall_ns')
    require(isinstance(row,dict) and all(type(row.get(k)) is int and row[k]>0 for k in fields), 'missing timer')
    t = [row[k] for k in fields]
    require(sorted(t)==t, 'non-nested durations')
    limit = (horizon-handoff-reserve)*PERIOD
    remainder = [horizon-handoff-((n+PERIOD-1)//PERIOD) for n in t[:3]]
    index = next((i for i,n in enumerate(t[:3]) if n>limit), None)
    require(index==next((i for i,m in enumerate(remainder) if m<reserve),None), 'tick rounding drift')
    parts = dict(zip((*LAYERS,'other_policy_wait','wall_outside_policy'),[t[0],*(b-a for a,b in zip(t,t[1:]))]))
    return dict(reserve=reserve,limit_ns=limit,first_miss='fits' if index is None else LAYERS[index],
                slack_ns={k:limit-n for k,n in zip(LAYERS,t)},nonoverlap_ns=parts)


def summarize(rows, horizon, handoff, reserves=(1,40,60)):
    require(isinstance(rows,list) and rows and len(set(reserves))==len(reserves)>0, 'empty or repeated window')
    counts = {}
    for r in reserves:
        reports = [budget(row,horizon,handoff,r) for row in rows]
        counts[str(r)] = dict(limit_ns=reports[0]['limit_ns'],
                              **{k:sum(x['first_miss']==k for x in reports) for k in (*LAYERS,'fits')})
    parts = {k:sum(x['nonoverlap_ns'][k] for x in reports) for k in reports[0]['nonoverlap_ns']}
    wall = sum(row['wall_ns'] for row in rows)
    require(sum(parts.values())==wall and sum(parts.values())-parts['wall_outside_policy']==
            sum(row['policy_wait_ns'] for row in rows), 'accounting drift')
    return dict(episodes=len(rows),horizon=horizon,handoff=handoff,period_ns=PERIOD,first_miss=counts,
                sim_ns=len(rows)*horizon*PERIOD,control_wall_ns=wall,
                all_policy_wait_ns=wall-parts['wall_outside_policy'],nonoverlap_ns=parts,online_score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('timings', type=Path, help='JSON array; exactly one decision per episode')
    cli.add_argument('--ticks', type=int, required=True)
    cli.add_argument('--handoff', type=int, required=True)
    cli.add_argument('--reserve', type=int, nargs='+', default=[1,40,60])
    args = cli.parse_args()
    print(json.dumps(summarize(json.loads(args.timings.read_bytes()),args.ticks,args.handoff,args.reserve),sort_keys=True))
