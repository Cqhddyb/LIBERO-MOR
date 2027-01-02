"""Decompose a timed binary hand-back from *all* measured alternative outcomes.

The final slot always means continuing without an edit. Durations in ns are
rounded up. The input is a panel of outcomes, not an action or a model answer.
"""
import argparse
import json

PERIOD_NS = 50_000_000
CATEGORIES = ('passed', 'missed_rescue', 'harmful_edit', 'lost_opportunity', 'neither_immediate_nor_now')


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _support(outcomes):
    _check(isinstance(outcomes, (list, tuple)) and len(outcomes) >= 2 and
           all(type(x) is bool for x in outcomes), 'provide one Boolean per slot, then the no-edit outcome')
    return len(outcomes) - 1


def opportunities(outcomes):
    """Exact slots, including disjoint windows. Never turn the last hit into a deadline."""
    end = _support(outcomes)
    yes = [i for i, passed in enumerate(outcomes) if passed]
    return dict(strict_at=yes, rescued_at=[] if outcomes[end] else yes.copy(),
                harmed_at=[i for i in range(end) if not outcomes[i]] if outcomes[end] else [])


def classify(outcomes, patch, wait_ns, *, period_ns=PERIOD_NS):
    """Judge an offline choice against silence and the edit still possible at reply time.

    `lost_opportunity` requires that neither option works now but the immediate
    edit would have succeeded. This is *not* proof that the actor would have
    requested that edit earlier. `neither_immediate_nor_now` does not rule out
    a useful intermediate slot or a different action outside this binary menu.
    """
    end = _support(outcomes)
    _check(type(patch) is bool and type(wait_ns) is type(period_ns) is int and wait_ns >= 0 and period_ns > 0,
           'need a Boolean decision, nonnegative wait and positive period in integer ns')
    lag = (wait_ns+period_ns-1)//period_ns
    slot = min(end, lag)
    actual = slot if patch else end
    fallback, now, immediate = outcomes[end], outcomes[slot], outcomes[0]
    passed = outcomes[actual]
    if passed:
        reason = 'passed'
    elif now:
        reason = 'missed_rescue'
    elif fallback:
        reason = 'harmful_edit'
    elif immediate:
        reason = 'lost_opportunity'
    else:
        reason = 'neither_immediate_nor_now'
    return dict(lag=lag, remaining=end-slot, option_slot=slot, applied_slot=actual, would_write=actual < end,
                fallback=fallback, immediate=immediate, available_patch=now, selected=passed, reason=reason)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pass-by-slot', required=True, help='strict bits starting at lag 0, ending with no edit')
    cli.add_argument('--grant-ticks', type=int, default=8)
    cli.add_argument('--wait-ns', type=int, required=True)
    cli.add_argument('--period-ns', type=int, default=PERIOD_NS)
    cli.add_argument('--choice', choices=('continue','patch'), required=True)
    args = cli.parse_args()
    if args.grant_ticks < 1 or len(args.pass_by_slot) != args.grant_ticks+1:
        cli.error('expected grant_ticks edits and one no-edit outcome')
    if set(args.pass_by_slot)-set('01') or args.period_ns <= 0 or args.wait_ns < 0:
        cli.error('need a complete binary table, nonnegative wait and positive period')
    bits = [ch == '1' for ch in args.pass_by_slot]
    result = classify(bits, args.choice == 'patch', args.wait_ns, period_ns=args.period_ns)
    print(json.dumps(dict(result, **opportunities(bits)), sort_keys=True))
