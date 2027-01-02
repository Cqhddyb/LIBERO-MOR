"""Atlas evaluator: can the same object be handled when named and spared when not named?

The grip is measured in one episode, collateral in the reciprocal episode. A
stable target grip is neither a first-choice label nor a successful placement.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_atlas_contact_cost as costs
import vla_diag_atlas_specificity as spec
from vla_diag_atlas_outcomes import cells, encode, pin, rate, read, require

SCHEMA = 'atlas-reciprocal-object-roles-v1'
CONTACT = ('none', 'brief', 'long')
POSE = ('within', 'outside')
FLAGS = ('grip', 'spared', 'grip_and_spared', 'grip_and_untouched_within', 'grip_and_brief_within',
         'same_episode', 'strict', 'strict_and_spared', 'tolerant', 'tolerant_and_spared')


@dataclass(frozen=True)
class Trial:
    body: str
    receiver: str
    other: str
    grip: bool
    strict: bool
    tolerant: bool
    other_cost: tuple


def status(cost):
    ticks, mm, deg = cost
    require(type(ticks) is int and 0 <= ticks <= 280 and all(
        type(v) in (float,int) and isfinite(v) and v >= 0 for v in (mm,deg)) and deg <= 180,
        'invalid bystander measures')
    duration, moved, tilted = costs.excess(cost)
    return ('long' if duration else 'brief' if ticks else 'none',
            'outside' if moved or tilted else 'within')


def direction(named, alternate):
    """Both object roles refer to named.body, never to a pair of different bodies."""
    require(named.body == alternate.other and named.other == alternate.body and
            named.receiver == alternate.receiver and len({named.body,named.other,named.receiver}) == 3,
            'not complementary physical roles')
    require(all(type(v) is bool for v in (named.grip,named.strict,named.tolerant)), 'non-Boolean grade')
    contact, pose = status(alternate.other_cost)
    spared = pose == 'within' and contact != 'long'
    local, scene = status(named.other_cost)
    return dict(grip=named.grip, spared=spared, contact=contact, pose=pose,
                grip_and_spared=named.grip and spared,
                grip_and_untouched_within=named.grip and spared and contact == 'none',
                grip_and_brief_within=named.grip and spared and contact == 'brief',
                same_episode=named.grip and scene == 'within' and local != 'long',
                strict=named.strict, strict_and_spared=named.strict and spared,
                tolerant=named.tolerant, tolerant_and_spared=named.tolerant and spared)


def summarize(edges):
    require(edges and all(len(pair)==2 for pair in edges), 'missing reciprocal measurements')
    duos = [(direction(a,b),direction(b,a)) for a,b in edges]
    rows = [item for pair in duos for item in pair]
    one = {key:sum(x[key] for x in rows) for key in FLAGS}
    two = {key:sum(a[key] and b[key] for a,b in duos) for key in FLAGS}
    require(two['grip_and_spared']==two['same_episode'] and
            one['grip_and_spared']==one['grip_and_untouched_within']+one['grip_and_brief_within'],
            'wrong role decomposition')
    sets = Counter((v['contact'],v['pose'],v['grip']) for v in rows)
    matrix = {c:{p:dict(grip=sets[c,p,True],no_grip=sets[c,p,False]) for p in POSE} for c in CONTACT}
    return dict(directions=len(rows),edges=len(duos),one=one,both=two,by_contact_and_pose=matrix,
                role_cells=cells((v['grip'],v['spared']) for v in rows),
                local_vs_reciprocal=cells((v['same_episode'],v['grip_and_spared']) for v in rows),
                spared_given_grip=rate(one['grip_and_spared'],one['grip']),
                both_spared_given_both_gripped=rate(two['grip_and_spared'],two['grip']))


def checked(plan, plan_pin, events, events_pin, trials):
    trials = tuple(trials)
    rooms, windows = spec.validated(plan, plan_pin, events, events_pin, trials)
    # validated has checked the full design/log and each raw trial and replay commitment.
    native = {row['key']:row['physical']['process'] for row in trials}
    roster = {r['request_id']:r for r in plan['requests'] if len(r['predicates'])==1}
    scopes = {i:costs.resolve(r) for i,r in roster.items()}
    cohorts = {}
    for name,observations in events['observations'].items():
        grouped = defaultdict(dict)
        for ev in observations:
            rid = ev['request']
            if rid not in roster:
                continue
            start = roster[rid]['start_id']
            g = rid.rsplit('--',1)[1]
            target,receiver,roles = scopes[rid]
            other, = [k for k,v in roles.items() if v=='other_target']
            proc = native[ev['key']]
            rec = costs.record(proc,scopes[rid])
            require(rec['strict'] is (g in windows[name][start][g].strict) and
                    set(proc['stable_grips'])=={target} and g not in grouped[start], 'target or grade changed')
            grouped[start][g] = Trial(target,receiver,other,bool(proc['stable_grips'][target]),
                                      rec['strict'],rec['tolerant'],rec['parts']['other_target'])
        require(grouped.keys()==rooms.keys(), 'missing starts')
        cohorts[name] = grouped
    return rooms,cohorts


def score(plan, plan_pin, events, events_pin, trials, *, profile_starts=None):
    rooms,cohorts = checked(plan, plan_pin, events, events_pin, trials)
    if profile_starts is not None:
        require(isinstance(profile_starts,(set,frozenset)) and profile_starts and
                profile_starts <= rooms.keys(), 'unknown profile starts')
    def summarize_peer(groups):
        def panel(starts):
            pairs = [(groups[s]['a'+r],groups[s]['b'+r]) for s in sorted(starts) for r in ('p','r')]
            return dict(starts=len(starts),**summarize(pairs))
        result = dict(full=panel(rooms),surfaces={x:panel({s for s in rooms if rooms[s]==x})
                                                 for x in sorted(set(rooms.values()))})
        if profile_starts is not None:
            result['profiles'] = panel(profile_starts)
        return result
    return dict(schema=SCHEMA,plan=plan_pin,events=events_pin,limits=list(costs.DEFAULT),
                excluded_joint=len(plan['requests'])-4*len(rooms),
                peers={name:summarize_peer(q) for name,q in cohorts.items()})


def display(card):
    print('Same physical object in two different episodes. Counts, not new trials.')
    print('peer | grip | grip + spare | no contact + within | brief + within | both directions: grip -> grip + spare')
    for name,peer in card['peers'].items():
        full = peer['full']
        a,b = full['one'],full['both']
        print(name, '|', str(a['grip'])+'/'+str(full['directions']), '|',a['grip_and_spared'],
              '|',a['grip_and_untouched_within'],'|',a['grip_and_brief_within'],'|',
              b['grip'],'->',b['grip_and_spared'],'of',full['edges'])
    print('card',pin(card))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('plan','events','trials'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--plan-pin',required=True)
    parser.add_argument('--events-pin',required=True)
    parser.add_argument('--out',type=Path)
    args = parser.parse_args()
    card = score(read(args.plan),args.plan_pin,read(args.events),args.events_pin,read(args.trials))
    if args.out:
        with args.out.open('xb') as dest:
            dest.write(encode(card)+b'\n')
    display(card)
