"""Matched, offline utility of selecting a retry under fixed second-object routing.

The caller must authenticate the four measured paths and two response maps before
this calculation. No queries, rollouts, imputation or choice of the better code.
"""
from collections import Counter
from itertools import product

if __package__:
    from . import vla_diag_rua_return_probes as probe, vla_diag_rua_split_card as judge
else:
    import vla_diag_rua_return_probes as probe, vla_diag_rua_split_card as judge

GOALS = judge.base.GOALS
METRICS = ('witnessed','strict','low_impact')
AXES = tuple(product(GOALS,repeat=2))  # desired goal, then first dispatch
need = probe.require


def align(answers, grid):
    """Key = (reset, desired assignment, first assignment). No outcome-dependent routing."""
    need(answers and set(answers)==set(grid),'missing or extra placements')
    resets = sorted({s for s,_,_ in grid})
    need(set(grid)=={(s,g,b) for s in resets for g,b in AXES}, 'partial reset')
    blocks = []
    for s in resets:
        group = {}
        for g,b in AXES:
            panel, results = grid[s,g,b], answers[s,g,b]
            need(set(results)==set(probe.CODES) and set(panel)==set(judge.ARMS),'incomplete code or intervention')
            state, = {p['start'] for p in panel.values()}
            need(state in judge.STATES and all(type(v[m]) is bool for v in panel.values() for m in METRICS),
                 'invalid branch verdict')
            # B must go to the user-specified bin even if the first dispatch was wrong.
            stay, change = ('keep','regrasp_a') if g==b else ('reroute_b','both')
            votes = {k:probe.decode(results[k],k) for k in probe.CODES}
            group[g,b] = (state,panel[stay],panel[change],votes)
        blocks.append(group)
    return blocks


def counts(cells):
    """A tie selects no path and gets zero credit; it is not physical damage."""
    d = Counter({k:0 for k in ('positions','hold_baseline','matched','gain','lost_to_retry',
                'lost_to_tie','retry','invalid','opportunities','rescued')})
    for state,held,changed,choice in cells:
        credit = False if choice is None else (changed if choice else held)
        opportunity = state=='wrong_bin' and changed and not held
        d.update(positions=1,hold_baseline=int(held),matched=int(credit),gain=int(not held and credit),
                 lost_to_retry=int(held and choice is True and not credit),lost_to_tie=int(held and choice is None),
                 retry=int(choice is True),invalid=int(choice is None),opportunities=int(opportunity),
                 rescued=int(opportunity and credit))
    d['net'] = d['matched']-d['hold_baseline']
    need(d['net']==d['gain']-d['lost_to_retry']-d['lost_to_tie'],'inconsistent matched accounting')
    return dict(d)


def utility(blocks, metric, code):
    """Expected totals under a uniform permutation of whole four-cell response blocks.

    For any recipient reset each donor occurs with probability 1/N, including itself.
    Both first placements for an instruction must use the same donor. This exact
    expectation does not make the N squared comparisons independent trials.
    """
    need(blocks and metric in METRICS and code in probe.CODES,'unregistered statistic')
    all_cells = [(state,a[metric],b[metric],votes[code]) for rows in blocks
                 for state,a,b,votes in rows.values()]
    observed = counts(all_cells)
    by_state = {k:counts([v for v in all_cells if v[0]==k]) for k in judge.STATES}
    answers = [{k:v[3][code] for k,v in group.items()} for group in blocks]
    outcomes = [{k:(v[1][metric],v[2][metric]) for k,v in group.items()} for group in blocks]
    def paired(outcome, choices):
        return sum(all(choices[g,b] is not None and outcome[g,b][choices[g,b]] for b in GOALS) for g in GOALS)
    observed.update(instructions=2*len(blocks),
                    both_placements=sum(paired(o,c) for o,c in zip(outcomes,answers,strict=True)),
                    both_hold=sum(paired(o,dict.fromkeys(AXES,False)) for o in outcomes))
    n = len(blocks)
    sums = Counter({k:0 for k in ('retry','invalid','matched','gain','lost_to_retry','lost_to_tie','both_placements')})
    # Single-placement totals depend only on marginals at a fixed goal and dispatch.
    for k in AXES:
        votes = Counter(d[k] for d in answers)
        for recipient in outcomes:
            held,changed = recipient[k]
            sums['retry'] += votes[True]
            sums['invalid'] += votes[None]
            sums['matched'] += votes[False]*held + votes[True]*changed
            sums['gain'] += votes[True]*(not held and changed)
            sums['lost_to_retry'] += votes[True]*(held and not changed)
            sums['lost_to_tie'] += votes[None]*held
    sums['both_placements'] = sum(paired(o,c) for o in outcomes for c in answers)
    need(sums['matched']==observed['hold_baseline']*n+sums['gain']-sums['lost_to_retry']-sums['lost_to_tie'] and
         all(sums[k]==observed[k]*n for k in ('retry','invalid')),'changed answer volume')
    return dict(observed=observed,by_state=by_state,
                reassigned=dict(denominator=n,numerators=dict(sums),
                    observed_minus_expected_numerator=observed['matched']*n-sums['matched']))


def summarize(answers, grid):
    blocks = align(answers,grid)
    return {code:{m:utility(blocks,m,code) for m in METRICS} for code in probe.CODES}
