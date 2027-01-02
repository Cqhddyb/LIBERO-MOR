"""Independent recount: index by grounded (predicate, body, destination), not slot IDs."""
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-348-atlas-repeat-paths'))
import archive348 as src
from vla_diag_atlas_outcomes import read, pin, require, encode


def recount(pairs):
    reverse = {}
    selected, strict, low = set(), set(), set()
    touches = {name:set() for name in ('none','brief','long')}
    pose = {name:set() for name in ('within','outside')}
    for edge,measurements in pairs.items():
        require(len(measurements)==2,'not a role reversal')
        for name,proc in measurements.items():
            k = edge,name
            peer, = set(measurements)-{name}
            reverse[k] = edge,peer
            term = proc['terminal']
            if term['grasp_first'] is not None:
                selected.add(k)
            if term['strict']:
                strict.add(k)
            if proc['quality']['tolerant']:
                low.add(k)
            body = measurements[peer]['collateral']['by_body'][name]
            count = body['contact_ticks']
            touches['none' if not count else 'long' if count>=3 else 'brief'].add(k)
            pose['within' if max(body['max_mm'],body['max_deg'])<=10+1e-9 else 'outside'].add(k)
    all_keys = set(reverse)
    require(all(reverse[reverse[k]]==k for k in reverse),'not reciprocal')
    spared = pose['within']-touches['long']
    local = {reverse[k] for k in spared} & selected
    joint = selected & spared
    def matrix(x,y):
        return dict(both=len(x&y),left_only=len(x-y),right_only=len(y-x),neither=len(all_keys-x-y))
    data = dict(grip=selected,spared=spared,grip_and_spared=joint,
                grip_and_untouched_within=joint&touches['none'],grip_and_brief_within=joint&touches['brief'],
                same_episode=local,strict=strict,strict_and_spared=strict&spared,tolerant=low,tolerant_and_spared=low&spared)
    one = {k:len(v) for k,v in data.items()}
    both = {k:len(v&{reverse[i] for i in v})//2 for k,v in data.items()}
    def fraction(d):
        a,b = d['grip_and_spared'],d['grip']
        return dict(yes=a,n=b,rate=a/b if b else None)
    table = {c:{p:dict(grip=len(x&y&selected),no_grip=len((x&y)-selected)) for p,y in pose.items()}
             for c,x in touches.items()}
    return dict(starts=len({k[0] for k in pairs}),directions=len(all_keys),edges=len(pairs),one=one,both=both,
                by_contact_and_pose=table,role_cells=matrix(selected,spared),local_vs_reciprocal=matrix(local,joint),
                spared_given_grip=fraction(one),both_spared_given_both_gripped=fraction(both))


def audit(card):
    plan,log = src.inputs()
    profile = read(HERE.parent/'codex-298-atlas-partner-triangle/plan.json')
    omitted = {f"atlas-transfer-v1--{r['scene']}--s{r['layout']}" for r in profile['excluded']}
    require(pin(profile)==card['profile_roster'] and card['plan']==src.PLAN and card['events']==src.EVENTS
            and card['excluded_joint']==674 and set(card['peers'])=={'molmo','tbd'} and card['limits']==[2,10,10],
            'wrong archive or scope')
    requests = {r['request_id']:r for r in plan['requests'] if len(r['predicates'])==1}
    bank = {}
    for trial in src.archive():
        if trial['physical']['process']['terminal']['horizon']==280:
            require(trial['key'] not in bank,'duplicate execution')
            bank[trial['key']] = trial
    for name,events in log['observations'].items():
        pairs,rooms = defaultdict(dict),{}
        for event in events:
            if event['request'] not in requests:
                continue
            r = requests[event['request']]
            pred,body,dest = r['predicates'][0]
            edge = r['start_id'],pred,dest
            trial = bank.pop(event['key'])
            require(body not in pairs[edge] and rooms.setdefault(edge,r['arena'])==r['arena'] and
                    pin(trial)==event['raw'] and trial['replay']==pin(trial['physical'])==event['replay'],
                    'duplicate goal or receipt mismatch')
            pairs[edge][body] = trial['physical']['process']
        require(len(pairs)==410 and len(set(rooms.values()))==6,'unpaired panel')
        matched = {k:v for k,v in pairs.items() if k[0].startswith('atlas-transfer-v1--') and k[0] not in omitted}
        require(len(matched)==306,'wrong sensitivity panel')
        result = dict(full=recount(pairs),profiles=recount(matched),surfaces={
            r:recount({k:v for k,v in pairs.items() if rooms[k]==r}) for r in set(rooms.values())})
        require(encode(result)==encode(card['peers'][name]),'different recount: '+name)
    require(len(bank)==24,'unmatched controls')


if __name__=='__main__':
    doc = read(HERE/'card.json')
    audit(doc)
    print('All directed, two-way, surface and profile counts agree:',pin(doc))
