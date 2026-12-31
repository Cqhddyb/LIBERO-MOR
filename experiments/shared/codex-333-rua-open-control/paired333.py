"""Matched outcome accounting after the organizer has independently judged each rollout.

This layer cannot establish task truth or provenance. Do not feed it actor self-reports.
The public examples call the original independent physical receipt readers first.
"""
import argparse
from collections import Counter
from itertools import product
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_open_control as oc
from vla_diag_rua_open_control import pin, require, valid

ROLES = dict(zip('ABCD',oc.ARMS,strict=True))
ENDPOINTS = ('strict','tolerant')
PAIRS = ('BA','BC','BD','CD')  # reference first, candidate second


def rate(n, d):
    return dict(count=n, total=d, fraction=n/d if d else None)


def transitions(bits):
    """A and B define observable strata, never a causal ceiling or a selected leaderboard."""
    require(all(type(m) is str and len(m)==4 and set(m)<={'0','1'} for m in bits), 'invalid pattern')
    counts = Counter(bits)
    table = {''.join(key):counts[''.join(key)] for key in product('01',repeat=4)}
    strata = {}
    for code,label in [('10','direct_only'),('01','fixed_only'),('11','both'),('00','neither')]:
        sub = [r for r in bits if r.startswith(code)]
        strata[label] = dict(total=len(sub), hybrid=rate(sum(r[2]=='1' for r in sub),len(sub)),
                             takeover=rate(sum(r[3]=='1' for r in sub),len(sub)))
    pairs = {}
    for ref,cand in PAIRS:
        i,j = ('ABCD'.index(c) for c in (ref,cand))
        n = Counter(r[i]+r[j] for r in bits)
        pairs[ref+'->'+cand] = dict(gain=n['01'],loss=n['10'],both_pass=n['11'],both_fail=n['00'],
                                    gain_given_failure=rate(n['01'],n['01']+n['00']),
                                    loss_given_success=rate(n['10'],n['10']+n['11']))
    return dict(patterns_ABCD=table, by_reference=strata, paired=pairs,
                success={r:rate(sum(b[i]=='1' for b in bits),len(bits)) for i,r in enumerate(ROLES)})


def summarize(plans, cases):
    """Pass the full ordered registration digests and trusted, replay-checked cases.

    One case = dict(transport=..., seal=..., verdicts={trial_key: {...}}).
    Do not derive the expected roster from the potentially incomplete result list.
    """
    require(type(plans) is list and plans and all(valid(x) for x in plans) and len(set(plans))==len(plans)
            and type(cases) is list and len(cases)==len(plans), 'incomplete or duplicate panel')
    bits = {e:[] for e in ENDPOINTS}
    totals = Counter()
    keys = set()
    changed = []
    by_request = []
    actor_pair = None
    for expected,item in zip(plans,cases,strict=True):
        require(type(item) is dict and set(item)=={'transport','seal','verdicts'}, 'missing case data')
        transport, outcomes = item['transport'],item['verdicts']
        result = oc.verify(transport,expected,item['seal'])
        reg = transport['registration']
        pair = (reg['upper'],reg['skill'])
        if actor_pair is None:
            actor_pair = pair
        require(pair==actor_pair, 'mixed actor pairs')
        arms = {row['arm']:row for row in transport['arms']}
        trials = [arms[role]['key'] for role in ROLES.values()]
        require(type(outcomes) is dict and set(outcomes)==set(trials) and not keys.intersection(trials),
                'missing, reused or unexpected key')
        keys.update(trials)
        for role, key in zip(ROLES.values(),trials,strict=True):
            verdict = outcomes[key]
            require(type(verdict) is dict and set(verdict)=={'receipt','replay',*ENDPOINTS} and
                    verdict['receipt']==pin(arms[role]) and valid(verdict['replay']) and
                    all(type(verdict[e]) is bool for e in ENDPOINTS), 'unbound or incomplete verdict')
        for endpoint in ENDPOINTS:
            mask = ''.join('1' if outcomes[k][endpoint] else '0' for k in trials)
            for i,first in enumerate(oc.ARMS):
                for j in range(i+1,len(oc.ARMS)):
                    contrast = result['comparisons'][first+'__'+oc.ARMS[j]]
                    if not contrast['ticks_different_command']:
                        require(mask[i]==mask[j], 'inconsistent deterministic endpoint')
            bits[endpoint].append(mask)
        d = result['arms']['takeover']
        for key in ('returned','actionable_returns','accepted_takeovers','takeovers_with_distinct_commands'):
            totals[key] += d[key]
        cd = result['comparisons']['hybrid__takeover']
        totals['requests_with_reclaim'] += int(d['accepted_takeovers']>0)
        totals['requests_with_writer_difference'] += int(cd['ticks_different_writer']>0)
        by_request.append(dict(plan=expected, patterns_ABCD={k:v[-1] for k,v in bits.items()},
                               accepted_takeovers=d['accepted_takeovers'],
                               first_changed_writer_CD=cd['first_writer_difference'],
                               first_changed_command_CD=cd['first_command_difference']))
        if cd['ticks_different_command']:
            changed.append(bits['strict'][-1])
    totals['requests_with_command_difference'] = len(changed)
    return dict(schema='matched-permissions-v1', registrations=pin(plans), requests=len(plans),
                arms=len(keys), permission_order=ROLES, takeover=dict(totals), by_request=by_request,
                changed_CD_strict=transitions(changed)['paired']['C->D'],
                endpoints={k:transitions(rows) for k,rows in bits.items()}, score=None)


def from_audit(reader,path,seal):
    """Adapter for completed 338/339-style panels. Never use a report without checking its source."""
    raw = reader.load(path)
    verified = reader.verify(raw,seal)
    plans, cases = [], []
    for tag in reader.TAGS:
        reg = reader.registration(tag)
        trials = [row for row in raw['trials'] if row['id'][:2]==tag]
        transport = dict(registration=reg,arms=[row['wire'] for row in trials])
        verdicts = {}
        for row in trials:
            proof = verified['trials'][row['id']]
            verdicts[row['wire']['key']] = dict(receipt=pin(row['wire']), replay=row['replay'],
                                                strict=proof['strict'], tolerant=proof['tolerant'])
        plans.append(pin(reg))
        cases.append(dict(transport=transport,seal=pin(transport),verdicts=verdicts))
    return plans, cases


def example(name):
    if name=='338':
        path = HERE.parent/'codex-338-rua-crossed-handback'
        sys.path.insert(0,str(path))
        import read338 as reader
        seal = 'd2c3504ac09a697e61f9ede824daca19fae019e08ba829b8dbe1b5c361340433'
    else:
        require(name=='339', 'unknown example')
        path = HERE.parent/'codex-339-rua-visual-handover'
        sys.path.insert(0,str(path))
        import read339 as reader
        seal = '98892e435af22cd768385181aff6adc8c77e6dc7b328718af55655a617c6f5de'
    plans, cases = from_audit(reader,path/'physical.json.gz',seal)
    return dict(source_seal=seal, **summarize(plans,cases))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    inputs = cli.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--example',choices=('338','339'))
    inputs.add_argument('--panel',type=Path,help='organizer-verified complete cases in JSON')
    cli.add_argument('--roster',type=Path,help='ordered array of registration digests')
    cli.add_argument('--plan',help='separately retained digest of the roster')
    cli.add_argument('--seal',help='separately retained digest of the cases')
    args = cli.parse_args()
    if args.example:
        if any(x is not None for x in (args.roster,args.plan,args.seal)):
            cli.error('example uses pinned inputs only')
        card = example(args.example)
    else:
        if not args.roster or not valid(args.plan) or not valid(args.seal):
            cli.error('panel requires --roster, --plan and --seal')
        plans, cases = oc.read(args.roster), oc.read(args.panel)
        require(pin(plans)==args.plan and pin(cases)==args.seal, 'panel or order changed')
        card = dict(source_seal=args.seal, **summarize(plans,cases))
    print(oc.encode(card).decode())


if __name__ == '__main__':
    main()
