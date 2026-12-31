"""Did the candidate improve or did its reference get worse?

Two complete, independently adjudicated panels on the same physical starts.
Sensor interventions must start after packet zero. Motor comparisons must
change both actors' motion banks. Not a judge, renderer or participant score.
"""
import argparse
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired333 as paired
from paired333 import oc, pin, require, valid, rate

VERSION = 'matched-condition-change-v1'
SIDES = ('before','after')
RELATION = {'00':'both_fail','01':'gain','10':'loss','11':'both_pass'}


def transitions(bits):
    """Use each task exactly once, never one observation per returned grant."""
    require(bits and all(len(r)==2 and all(type(mask) is str and len(mask)==4 and set(mask)<={'0','1'}
                                           for mask in r) for r in bits), 'expected pairs of ABCD outcomes')
    arms, contrasts = {}, {}
    for i,arm in enumerate(paired.ROLES):
        n = Counter(RELATION[x[i]+y[i]] for x,y in bits)
        arms[arm] = dict(**{k:n[k] for k in RELATION.values()},
                         before=rate(n['both_pass']+n['loss'],len(bits)),
                         after=rate(n['both_pass']+n['gain'],len(bits)),
                         gain_given_failure=rate(n['gain'],n['both_fail']+n['gain']),
                         loss_given_success=rate(n['loss'],n['both_pass']+n['loss']))
    for ref,cand in paired.PAIRS:
        i,j = ('ABCD'.index(k) for k in (ref,cand))
        cells = Counter((RELATION[x[i]+x[j]], RELATION[y[i]+y[j]]) for x,y in bits)
        matrix = {x:{y:cells[x,y] for y in RELATION.values()} for x in RELATION.values()}
        old = sum(matrix['gain'].values())
        kept = matrix['gain']['gain']
        new = dict(candidate_improved=cells['both_fail','gain'],
                   reference_worsened=cells['both_pass','gain'],
                   reversal=cells['loss','gain'])
        lost = dict(candidate_worsened=cells['gain','both_fail'],
                    reference_improved=cells['gain','both_pass'],
                    reversal=cells['gain','loss'])
        contrasts[ref+'->'+cand] = dict(before_to_after=matrix,retained=rate(kept,old),
                                        lost_gains=sum(lost.values()),lost_gain_origin=lost,
                                        new_gains=sum(new.values()),new_gain_origin=new)
    return dict(by_permission=arms, relative_to_reference=contrasts)


def compare(mode, left, right):
    """Inputs are matched up to the first *applied* command difference for motor changes.

    For sensor changes compare deterministic proposals only on common input histories.
    Later histories can differ even if a subsequent packet matches.
    """
    first_command = first_packet = None
    for x,y in zip(left['rows'],right['rows'],strict=True):
        if x['packet']!=y['packet'] and first_packet is None:
            first_packet = x['tick']
        require(first_packet!=0, 'different initial packet')
        if mode=='sensor' and first_packet is None:
            require(all(x[k]==y[k] for k in ('upper','skill','delegate')), 'changed before sensor difference')
        if mode=='motor' and first_command is None:
            require(x['packet']==y['packet'], 'packet mismatch before motion diverged')
        if first_command is None and x['applied']!=y['applied']:
            first_command = x['tick']+next(i for i,(a,b) in enumerate(zip(x['applied'],y['applied'],strict=True)) if a!=b)
    return dict(first_command=first_command,first_packet=first_packet)


def align(mode, pair, anchor):
    before,after = (pair[k]['case'] for k in SIDES)
    x,y = (c['transport']['registration'] for c in (before,after))
    require(x['index']==y['index'] and x['instruction']==y['instruction'], 'different request or rotation')
    changes = {k for k in ('start','upper','skill') if x[k]!=y[k]}
    require(changes==({'start'} if mode=='sensor' else {'upper','skill'}), 'unexpected change of actors or condition')
    commands = {}
    for a,b in product(before['transport']['arms'],after['transport']['arms']):
        diff = compare(mode,a,b)
        if a['arm']==b['arm']:
            commands[a['arm']] = diff
        if diff['first_command'] is None:
            require(all(before['verdicts'][a['key']][f]==after['verdicts'][b['key']][f]
                        for f in paired.ENDPOINTS), 'same physical commands, different endpoint')
    return (anchor,x['instruction']), {letter:commands[name] for letter,name in paired.ROLES.items()}


def summarize(roster, cases, plan, seal):
    require(valid(plan) and valid(seal) and pin(roster)==plan and pin(cases)==seal, 'roster or receipts changed')
    require(type(roster) is dict and set(roster)=={'schema','mode','requests'} and roster['schema']==VERSION
            and roster['mode'] in ('sensor','motor'), 'unknown comparison')
    requests = roster['requests']
    require(type(requests) is list and requests and type(cases) is list and len(requests)==len(cases),
            'incomplete panel')
    for expected,pair in zip(requests,cases,strict=True):
        require(type(expected) is dict and set(expected)=={'handover',*SIDES} and all(map(valid,expected.values()))
                and type(pair) is dict and set(pair)==set(SIDES), 'pairing fields')
        for k in SIDES:
            side = pair[k]
            require(type(side) is dict and set(side)=={'handover','case'} and
                    side['handover']==expected['handover'], 'different handover')
    panels = {k:paired.summarize([r[k] for r in requests],[p[k]['case'] for p in cases]) for k in SIDES}
    keys = {key for p in cases for k in SIDES for key in p[k]['case']['verdicts']}
    require(len(keys)==len(requests)*8, 'repeated trial key across conditions')
    identities = set()
    details = []
    for i,(expected,pair) in enumerate(zip(requests,cases,strict=True)):
        identity,changes = align(roster['mode'],pair,expected['handover'])
        require(identity not in identities, 'renamed duplicate handover and instruction')
        identities.add(identity)
        bits = {f:[panels[k]['by_request'][i]['patterns_ABCD'][f] for k in SIDES] for f in paired.ENDPOINTS}
        details.append(dict(registered=expected,patterns_before_after=bits,changes=changes))
    endpoints = {f:transitions([d['patterns_before_after'][f] for d in details]) for f in paired.ENDPOINTS}
    return dict(schema=VERSION,mode=roster['mode'],plan=plan,seal=seal,requests=len(requests),trials=len(keys),
                endpoints=endpoints,by_request=details,score=None)


def build_case(jobs, rows, scores):
    """Example adapters only: called AFTER checking the complete physical receipts."""
    require(len(jobs)==len(rows)==len(scores)==4 and len({r['start'] for r in rows})==1, 'wrong quartet')
    reg = jobs[0]['registration']
    require(all(j['registration']==reg and j['key']==r['wire']['key'] for j,r in zip(jobs,rows,strict=True)),
            'unmatched enrollment')
    transport = dict(registration=reg,arms=[r['wire'] for r in rows])
    verdicts = {r['wire']['key']:dict(receipt=pin(r['wire']),replay=r['replay'],
                **{e:s[e] for e in paired.ENDPOINTS}) for r,s in zip(rows,scores,strict=True)}
    return dict(handover=rows[0]['start'],case=dict(transport=transport,seal=pin(transport),verdicts=verdicts))


def held_sensor(n):
    """Do not use a partial hold panel even to illustrate a single condition."""
    require(type(n) is int and n in (1,2), 'invalid sensor condition')
    path = paired.HERE.parent/'codex-339-rua-visual-handover'
    sys.path.insert(0,str(path))
    import read_hold339 as hold
    original,base = hold.reference()
    raw = hold.load(path/'hold.json.gz')
    report = hold.verify(raw,'fdeebcb195da518d74f63ec5dbb5762240ff54b72878297eac38f93eb17e0ca6')
    require(oc.encode(report)==oc.encode(oc.read(path/'hold-card.json')), 'changed sensor source')
    scores = report['holds'][str(n)]['trials']
    trials = {r['trial']['id']:r['trial'] for r in raw['trials']}
    roster = dict(schema=VERSION,mode='sensor',requests=[])
    cases = []
    for tag in hold.TAGS:
        a = [j for j in hold.clean.tickets() if j['id'][:2]==tag]
        b = [j for j in hold.tickets() if j['count']==n and j['id'][:2]==tag]
        roster['requests'].append(dict(handover=pin(hold.clean.baseline()['starts'][tag]),
                                       before=pin(a[0]['registration']),after=pin(b[0]['registration'])))
        cases.append(dict(before=build_case(a,[original[j['id']] for j in a],[base[j['id']] for j in a]),
                          after=build_case(b,[trials[j['id']] for j in b],[scores[j['id'][:3]] for j in b])))
    return roster,cases


def text(card):
    lines = [f"{card['mode']}: {card['requests']} matched requests, {card['trials']} trials (not independent)"]
    for endpoint,table in card['endpoints'].items():
        lines.append(f'{endpoint}: before -> after, successes (gain, loss)')
        for k,v in table['by_permission'].items():
            lines.append(f"  {k}  {v['before']['count']} -> {v['after']['count']} (+{v['gain']}, -{v['loss']})")
        for k,c in table['relative_to_reference'].items():
            r,n = c['retained'],c['new_gain_origin']
            kept = f"{r['count']}/{r['total']}" if r['total'] else 'n/a'
            lines.append(f"  {k} retained wins {kept}; new {c['new_gains']}: candidate improved "
                         f"{n['candidate_improved']}, reference worsened {n['reference_worsened']}, "
                         f"reversal {n['reversal']}")
    return '\n'.join(lines)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    inputs = cli.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--example',choices=('hold1','hold2'))
    inputs.add_argument('--panel',type=Path)
    cli.add_argument('--roster',type=Path)
    cli.add_argument('--text',action='store_true',help='short readable report instead of JSON')
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    args = cli.parse_args()
    if args.example:
        if any(v is not None for v in (args.roster,args.plan,args.seal)):
            cli.error('do not override fixed example inputs')
        roster,cases = held_sensor(int(args.example[-1]))
        result = summarize(roster,cases,pin(roster),pin(cases))
    else:
        if not args.roster or not valid(args.plan) or not valid(args.seal):
            cli.error('specify --roster, --plan and --seal separately')
        result = summarize(oc.read(args.roster),oc.read(args.panel),args.plan,args.seal)
    print(text(result) if args.text else oc.encode(result).decode())


if __name__=='__main__':
    main()
