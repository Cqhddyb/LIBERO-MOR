"""Trusted post-judgment accounting for lockstep episodes with a live reporting deadline.

Input rows are verified by the evaluator, never by the policy. The caller must
first bind the exact roster and replay each executed prefix. Use a distinct
card for every split, controller, sensor profile, runtime and clock scope.
"""
from __future__ import annotations

from collections import Counter

if __package__:
    from .vla_diag_rua_completion import completion, fraction
else:
    from vla_diag_rua_completion import completion, fraction


def _need(ok,reason):
    if not ok:
        raise ValueError(reason)


def timed_report(rows,*,horizon,hz,limit_ns):
    """Summarize all scheduled episodes in a group, not just those with replies.

    Require a fixed horizon. `strict=None` iff truncated; missing/invalid
    independent evidence on a complete episode must fail the caller's audit.
    The two wait counters must measure disjoint blocking on the host clock.
    """
    _need(all(type(x) is int and x>0 for x in (horizon,hz,limit_ns)),'bad budget')
    keys = set()
    statuses = Counter()
    pairs = []
    totals = Counter()
    verified = 0
    missing_positive = 0
    for row in rows:
        _need(set(row)=={'key','ticks','wall_ns','camera_ns','call_ns','strict','final'},'unknown episode format')
        key = row['key']
        _need(type(key) is str and key and key not in keys,'missing or duplicated evidence')
        keys.add(key)
        ticks,wall,camera,calls = (row[k] for k in ('ticks','wall_ns','camera_ns','call_ns'))
        _need(all(type(x) is int and x>=0 for x in (ticks,wall,camera,calls)) and ticks<=horizon
              and wall>0 and camera+calls<=wall,'invalid timing or horizon')
        y,f = row['strict'],row['final']
        _need(type(y) is bool if ticks==horizon else y is None,'physical outcome not supported by horizon')
        verified += int(y is True)
        totals.update(ticks=ticks,wall_ns=wall,camera_ns=camera,call_ns=calls,other_ns=wall-camera-calls,
                      expired=int(wall>=limit_ns),complete=int(ticks==horizon),
                      excess_ns=max(0,wall-limit_ns))
        status = 'no_terminal_ticket'
        if f is not None:
            status = f['status']
            _need(ticks==horizon and f['frame']==ticks and f['elapsed_ns']==wall and
                  f['wall_reached'] is (wall>=limit_ns),'unbound declaration')
            parts = [f[k] for k in ('control_ns','sensor_ns','other_terminal_ns','reply_interval_ns')]
            _need(all(type(v) is int and v>=0 for v in parts) and sum(parts)==wall,'bad phase clocks')
            _need(status in ('received','sensor_expired','reply_expired','invalid','not_received') and
                  (wall>=limit_ns if status.endswith('_expired') else
                   wall<limit_ns if status in ('received','invalid') else True),'unknown or inconsistent status')
            _need(f['choice'] in ('DONE','FAILED') if status=='received' else f['choice'] is None,
                  'unaccepted answer used as declaration')
            if status=='received':
                pairs.append((y,f['choice']))
        statuses[status] += 1
        missing_positive += int(y is True and status!='received')
    _need(keys,'empty panel')
    n,full = len(keys),totals['complete']
    matrix = completion(pairs)
    joint = matrix['verified_done']['n']
    return dict(scheduled=n,horizon=horizon,hz=hz,limit_ns=limit_ns,totals=dict(totals),
                simulated_seconds=totals['ticks']/hz,wall_minus_sim_seconds=totals['wall_ns']/1e9-totals['ticks']/hz,
                physical_unknown=n-full,strict_among_complete=fraction(verified,full),
                strict_without_accepted_answer=missing_positive,statuses=dict(statuses),
                accepted=fraction(len(pairs),n),verified_and_reported=joint,accepted_only=matrix)
