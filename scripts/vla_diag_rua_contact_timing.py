"""When did a changed RUA command meet the object? Evaluator only; no new policy calls.

Input: one authenticated Atlas single-placement quartet, already physically verified
by the host. Do not substitute a controller's DONE reply for the contact evidence.
"""
import argparse
from itertools import combinations
from math import isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_atlas_contact_cost as cost
import vla_diag_atlas_metrics as metrics
import vla_diag_rua_open_control as oc
from vla_diag_atlas_outcomes import read, pin, encode, require, digest

VERSION = 'rua-atlas-contact-clock-v1'
N = oc.TICKS
WRITERS = ('direct','skill')


def scope(plan):
    require(set(plan)=={'schema','scene','layout','goal','request','bddl','registration','start'} and
            plan['schema']==VERSION and digest(plan['start']) and plan['scene'] in cost.atlas.SCENES and
            plan['goal'] in ('ap','ar','bp','br'), 'unsupported plan')
    scene = cost.atlas.SCENES[plan['scene']]
    meta, _ = scene.compile(plan['layout'], plan['goal'])
    require(meta['request_id']==plan['request'] and meta['bddl_sha256']==plan['bddl'] and
            plan['registration']['instruction']==pin(meta['instruction']), 'wrong task, scene or language')
    return cost.resolve(dict(meta, prompt=meta['instruction']))


def steps(bits):
    """Measurement at step i+1 follows the action at zero-based index i."""
    return [i+1 for i, hit in enumerate(bits) if hit]


def span(flags):
    live = steps(flags)
    return dict(ticks=len(live), first=live[0] if live else None, last=live[-1] if live else None)


def after_three(flags):
    return next((i for i in range(3,len(flags)+1) if all(flags[i-3:i])), None)


def at_cut(masks):
    """Only samples available before a differing command; no post-action leakage."""
    recent = len(masks) - len(masks.rstrip('0')) if masks.rstrip('0') else None
    if not masks:
        mode = 'not_sampled'
    elif masks.endswith('777'):
        mode = 'bilateral_three'
    elif masks[-1] in '567':
        mode = 'other_finger'
    elif masks[-1] == '4':
        mode = 'robot_only'
    else:
        mode = 'no_current_contact'
    return dict(mode=mode, gap_since_robot=recent, previous_bilateral_three='777' in masks)


def channel(events, name):
    return [v!='0' for v in events['contact'][name]]


def expose(events, names):
    contact = events['contact']
    target, receiver, others = names
    require(set(events)=={'goal','contact','closing'} and set(contact)=={target,receiver,*others}, 'body set')
    for values, alphabet in [(events['goal'],'01'),(events['closing'],'01')]+[(s,'04567') for s in contact.values()]:
        require(type(values) is str and len(values)==N and set(values)<=set(alphabet), 'bad event stream')
    aux = [[contact[n][i] for n in others] for i in range(N)]
    return dict(target=channel(events,target), target_bilateral=[x=='7' for x in contact[target]],
                receiver=channel(events,receiver), bystander=[any(v!='0' for v in row) for row in aux],
                bystander_fingers=[any(v in '567' for v in row) for row in aux])


def check_events(plan, events, proc, names, signals):
    """Rebuild the legacy terminal streaks and the full robot contact union."""
    touch = events['contact']
    fingers = [{n:int(s[i]) & 3 for n,s in touch.items() if s[i] in '567'} for i in range(N)]
    rebuilt = metrics.score(plan['scene'],plan['goal'],horizon=N,goal_met=[v=='1' for v in events['goal']],
                            fingers=fingers,executed_gripper=[1 if v=='1' else -1 for v in events['closing']])
    require(set(proc)==set(rebuilt)-{'clock'} and all(encode(proc[k])==encode(v) for k,v in rebuilt.items()
            if k not in ('quality','clock','collateral')), 'terminal or grasp event mismatch')
    col = proc['collateral']
    require(type(col['contact_ticks']) is int and col['contact_ticks']==sum(signals['bystander']) and
            set(col['by_body'])==set(names[2]), 'wrong bystander union')
    for n, body in col['by_body'].items():
        mm, deg = body['max_mm'], body['max_deg']
        require(type(body['contact_ticks']) is int and body['contact_ticks']==sum(channel(events,n)) and
                all(type(x) in (float,int) and isfinite(x) and x>=0 for x in (mm,deg)) and
                body['within_limits'] is (max(mm,deg)<=10+cost.EPS), 'bad body evidence')
    result = cost.record(proc,names)
    require(col['minimal_effect'] is (not any(cost.excess(result['cost']))) and
            result['run3'] is (after_three(signals['bystander_fingers']) is not None), 'wrong impact verdict')
    require(proc['quality']['with_light_contact'] is (result['tolerant'] and result['cost'][0]>0),
            'incorrect brush tag')
    return result


def terminal_window(goal, events, endpoint):
    labels = ('ap','ar','bp','br')
    windows = endpoint['window']
    require(type(windows) is list and len(windows)==4 and all(type(s) is str and len(s)==10 and
            set(s)<=set('0123') for s in windows), 'invalid goal windows')
    raw = dict(zip(labels,windows,strict=True))
    require(events['goal'][-10:]==''.join(str(int(v)&1) for v in raw[goal]) and
            encode(endpoint['predicates'])==encode({k:set(s)<=set('13') for k,s in raw.items()}) and
            encode(endpoint['supported'])==encode({k:s=='3'*10 for k,s in raw.items()}), 'goal window drift')


def lane(plan, row, names):
    require(set(row)=={'wire','online','replay','events','start'} and row['start']==plan['start'], 'wrong handover')
    online, ev = row['online'], row['events']
    calls = row['wire']['rows']
    actions = [x for call in calls for x in call['applied']]
    writers = [call['writer'] for call in calls for _ in call['applied']]
    phy, states = online['physical'], online['state_trace']
    require(pin(online)==row['replay'] and len(states)==N and all(map(digest,states)) and
            pin(states)==phy['states_sha256'] and states[-1]==phy['end'] and phy['actuation'] is None and
            pin(actions)==online['action_trace'] and digest(phy['commands_sha256']) and digest(online['ee_sha256']),
            'not the replayed command and state stream')
    signals = expose(ev,names)
    terminal_window(plan['goal'],ev,phy['endpoint'])
    result = check_events(plan,ev,phy['process'],names,signals)
    by_writer = {}
    for who in WRITERS:
        selected = [i for i,w in enumerate(writers) if w==who]
        by_writer[who] = dict(ticks=len(selected),**{k:sum(x[i] for i in selected) for k,x in signals.items()})
    touched = steps(signals['bystander'])
    third = touched[2] if len(touched)>=3 else None
    window = dict(judge=result, spans={k:span(v) for k,v in signals.items()}, by_writer=by_writer,
                  bystander_third=third, third_writer=writers[third-1] if third else None,
                  bystander_finger_run3=after_three(signals['bystander_fingers']))
    # These raw streams remain evaluator-side. The published card has counts and boundaries only.
    trace = dict(states=states, events=ev, commands=actions, writers=writers, signals=signals,
                 mask=ev['contact'][names[0]], judge=result, physical=pin(phy))
    return window, trace


def continuation(trace, cut):
    signals = trace['signals']
    contact = signals['target'][cut:]
    first = after_three(signals['target_bilateral'][cut:])
    return dict(target_ticks=sum(contact), bystander_ticks=sum(signals['bystander'][cut:]),
                bilateral_ticks=sum(signals['target_bilateral'][cut:]),
                first_suffix_bilateral_three=cut+first if first is not None else None)


def outcome(a,b):
    return ('both_fail','gain','loss','both_pass')[2*int(a)+int(b)]


def contrast(a,b,stamp):
    cmd = next((i for i,(x,y) in enumerate(zip(a['commands'],b['commands'],strict=True)) if x!=y),None)
    writer = next((i for i,(x,y) in enumerate(zip(a['writers'],b['writers'],strict=True)) if x!=y),None)
    cut = N if cmd is None else cmd
    require(stamp['shared_command_prefix']==cut and stamp['first_writer_difference']==writer and
            stamp['first_command_difference']==cmd, 'control prefix drift')
    require(a['states'][:cut]==b['states'][:cut] and all(a['events'][k][:cut]==b['events'][k][:cut]
            for k in ('goal','closing')) and all(seq[:cut]==b['events']['contact'][n][:cut]
            for n,seq in a['events']['contact'].items()), 'event or state drift before changed command')
    if cmd is None:
        require(a['physical']==b['physical'], 'identical commands, different physical receipts')
        split = None
    else:
        used = sum(a['signals']['bystander'][:cut])
        split = dict(before=at_cut(a['mask'][:cut]), prior_bystander_ticks=used, already_over_two=used>2,
                     left=continuation(a,cut),right=continuation(b,cut))
    return dict(writer=writer, command=cmd, split=split,
                **{k:outcome(a['judge'][k],b['judge'][k]) for k in ('strict','relaxed','tolerant')})


def score(plan, plan_pin, rows, rows_pin):
    require(pin(plan)==plan_pin and pin(rows)==rows_pin and type(rows) is list and len(rows)==4,
            'wrong plan or quartet')
    names = scope(plan)
    reg = plan['registration']
    doc = dict(registration=reg,arms=[r['wire'] for r in rows])
    wire = oc.verify(doc,pin(reg),pin(doc))
    arms, raw = {}, {}
    for row in rows:
        name = row['wire']['arm']
        arms[name],raw[name] = lane(plan,row,names)
    pairs = {x+'__'+y:contrast(raw[x],raw[y],wire['comparisons'][x+'__'+y])
             for x,y in combinations(oc.ARMS,2)}
    return dict(schema=VERSION,plan=plan_pin,receipts=rows_pin,request=plan['request'],
                arms=arms,contrasts=pairs,participant_score=None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan',type=Path)
    ap.add_argument('trials',type=Path)
    ap.add_argument('--plan-pin',required=True)
    ap.add_argument('--receipts-pin',required=True)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--check',type=Path)
    args = ap.parse_args()
    card = score(read(args.plan),args.plan_pin,read(args.trials),args.receipts_pin)
    if args.check:
        require(encode(card)==encode(read(args.check)), 'card drift')
    if args.out:
        with args.out.open('xb') as out:
            out.write(encode(card)+b'\n')
    print('contact card',pin(card))
