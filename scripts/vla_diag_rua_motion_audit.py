"""Audit one absolute-position control segment, not a task. Python 3.10+, stdlib only."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

SOURCE = '7791fd0b17c1970f981b7bfb676e9f59de5be19b8f657534e8612f08d35ec4a0'


def require(condition, label):
    if not condition:
        raise ValueError(label)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'duplicate key: {key}')
        result[key] = value
    return result


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def finite(value):
    return type(value) in (float, int) and abs(value) <= sys.float_info.max


def fields(obj, expected):
    require(type(obj) is dict and set(obj) == set(expected.split()), 'wrong or missing fields: '+expected)


def audit(segment):
    """All vectors are in the same declared native actuator order, without masking."""
    fields(segment, 'schema id axes planned start_tick budget dt_s executed terminal tool_ok reported_steps')
    x = segment
    require(x['schema']=='rua-absolute-position-v1' and type(x['id']) is str and x['id'].strip(),
            'require a named absolute-position segment')
    axes, targets, steps = x['axes'], x['planned'], x['executed']
    require(type(axes) is list and axes and type(targets) is list and targets and type(steps) is list,
            'missing axes, targets or ledger')
    require(type(x['start_tick']) is int and x['start_tick']>=0 and type(x['budget']) is int and
            x['budget']>0 and len(steps)<=x['budget'] and finite(x['dt_s']) and x['dt_s']>0,
            'invalid starting clock or over budget')
    names, roles = set(), set()
    for axis in axes:
        fields(axis, 'name role unit tolerance')
        name, role = axis['name'], axis['role']
        require(type(name) is str and name.strip() and name not in names and role in ('arm','finger')
                and axis['unit'] in ('rad','m') and finite(axis['tolerance']) and axis['tolerance']>=0,
                'invalid or duplicated axis')
        names.add(name)
        roles.add(role)
    require(roles=={'arm','finger'}, 'must observe both arm and fingers')

    def vector(values):
        require(type(values) is list and len(values)==len(axes) and all(map(finite,values)),
                'invalid or missing actuator value')

    for values in targets:
        vector(values)
    changes, held, changed_extra = [0]*len(axes), 0, 0
    for i, step in enumerate(steps):
        fields(step, 'tick sim_s applied measured')
        require(type(step['tick']) is int and step['tick']==x['start_tick']+i+1 and
                finite(step['sim_s']) and math.isclose(step['sim_s'],(i+1)*x['dt_s'],rel_tol=0,abs_tol=1e-8),
                'nonconsecutive step or elapsed simulation time')
        vector(step['applied'])
        vector(step['measured'])
        if i < len(targets):
            for j, actual in enumerate(step['applied']):
                changes[j] += actual!=targets[i][j]
        elif step['applied']==targets[-1]:
            held += 1
        else:
            changed_extra += 1

    unknown = x['terminal']=='unknown_execution'
    require(x['terminal'] in ('returned','truncated','unknown_execution'), 'invalid terminal')
    if unknown:
        require(x['tool_ok'] is None and x['reported_steps'] is None, 'cannot settle an unconfirmed request')
    else:
        require(type(x['reported_steps']) is int and x['reported_steps']==len(steps) and type(x['tool_ok']) is bool,
                'tool and ledger differ')
        require(x['terminal']!='truncated' or not x['tool_ok'], 'truncation cannot report OK')
    result = dict(schema='rua-motion-check-v1', id=x['id'], input_sha256=hashlib.sha256(canonical(x)).hexdigest(),
                  terminal=x['terminal'], tool_ok=x['tool_ok'], planned_ticks=len(targets),
                  confirmed_ticks=len(steps), confirmed_sim_s=len(steps)*x['dt_s'],
                  unconfirmed_planned_ticks=max(0,len(targets)-len(steps)),
                  changes_at_planned_ticks={a['name']:n for a,n in zip(axes,changes)},
                  extra_final_holds=held, extra_other=changed_extra,
                  remaining_ticks=None if unknown else x['budget']-len(steps),
                  tracking=None, task_score=None, retry=False)
    if unknown or not steps or len(steps)<len(targets):
        return result

    def within(row, goal):
        by_role = {}
        errors = {}
        for a, q, u in zip(axes,row,goal,strict=True):
            error = abs(q-u)
            require(finite(error),'nonfinite difference')
            errors[a['name']] = error
            key = a['role']
            by_role[key] = by_role.get(key,True) and error <= a['tolerance']
        return dict(error=errors, within=by_role, both=all(by_role.values()))

    # Only terminal measurements. A previously crossed tolerance is not a hold.
    end = steps[-1]
    intended = within(end['measured'],targets[-1])
    result['tracking'] = dict(intended=intended, applied=within(end['measured'],end['applied']),
                              tool_ok_outside_intended=x['tool_ok'] and not intended['both'])
    return result


def published():
    """Reconstruct all four 363 inputs using the pre-run plan, not their outcomes."""
    root = Path(__file__).resolve().parents[1]/'experiments/shared/codex-363-rua-single-arm-settling'
    sys.path.insert(0,str(root))
    import bench363 as b
    doc = json.loads((root/'receipt.json').read_bytes(),object_pairs_hook=unique)
    require(doc['seal']==SOURCE,'unregistered experiment')
    checked = b.check(doc)
    for row in doc['sessions']:
        case = row['case']
        commands = [u for r in row['requests'] for u in r['args']['groups']['joint']['values']]
        x = dict(schema='rua-absolute-position-v1', id=case,
                 axes=[dict(name=name,role='arm' if i<7 else 'finger',unit='rad' if i<7 else 'm',
                            tolerance=.01 if i<7 else .001) for i,name in enumerate(b.NAMES)],
                 planned=b.native(case), start_tick=0,budget=b.CASES[case][2],dt_s=.05,
                 executed=[dict(tick=s['tick'],sim_s=s['time'],applied=u,measured=s['q'])
                           for s,u in zip(row['states'][1:],commands,strict=True)],
                 terminal='truncated' if row['worker']['error']=='truncated' else 'returned',
                 reported_steps=row['reported_steps'],tool_ok=row['worker']['ok'])
        result = audit(x)
        ref = checked[case]
        end = result['tracking']['intended']
        require(result['confirmed_ticks']==ref['charged'] and result['planned_ticks']==ref['requested'] and
                result['extra_final_holds']==ref['extra'] and result['extra_other']==0 and
                result['remaining_ticks']==ref['remaining'] and result['confirmed_sim_s']==ref['sim_s'] and
                not any(result['changes_at_planned_ticks'].values()) and
                end['both']==ref['both'] and end['within']==dict(arm=ref['arm_ok'],finger=ref['fingers_ok']) and
                max(end['error'][k] for k in b.JOINTS)==ref['arm_rad'] and
                1000*max(end['error'][k] for k in b.FINGERS)==ref['finger_mm'], '363 mismatch')
        yield x, result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--input',type=Path,help='one native position segment JSON')
    choice.add_argument('--published',action='store_true',help='recount the four 363 receipts')
    choice.add_argument('--example',choices=['fingers','reach','tight','sequence'],help='print one input')
    args=p.parse_args()
    if args.input:
        out = audit(json.loads(args.input.read_bytes(),object_pairs_hook=unique))
    else:
        items = list(published())
        out = (next(x for x,_ in items if x['id']==args.example) if args.example else
               dict(source=SOURCE,segments=[r for _,r in items]))
    print(json.dumps(out,allow_nan=False,sort_keys=True,indent=2))
