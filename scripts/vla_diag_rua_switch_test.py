"""When do both live successes require opposite first decisions? Post-run controls only."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_rua_interface_pair import GOALS, OUTCOMES, audit300, external, host, need, pin, readout

# The two arms must agree on the *requested*, not predicted, second destination.
AVAILABLE = ('neither','wait_only','retry_only','either')
GROUPS = ('unresolved','same_state','missing_path','other_feasible','must_switch')
STATES = ('ready','wrong_bin','ambiguous','unconfirmed')


def reference(q,tab):
    need(set(tab)=={'keep','reroute_b','regrasp_a','both'} and
         len({v['start'] for v in tab.values()})==1 and tab['keep']['start'] in STATES,
         'unmatched physical controls')
    a,b = ('keep','regrasp_a') if q['goal']==q['initial'] else ('reroute_b','both')
    need(all(type(tab[k][m]) is bool for m in OUTCOMES for k in tab),'nonbinary reference')
    paths = {m:AVAILABLE[int(tab[a][m])+2*int(tab[b][m])] for m in OUTCOMES}
    return dict(slot=q['slot'],initial=q['initial'],goal=q['goal'],start=tab[a]['start'],paths=paths,
                text=pin(q['prompts']),images=pin(q['rgb']),prefix=pin([q['reset'],q['prefix'],q['handback']]))


def category(x,y,m):
    """Never consult the participant's commands, latency, final state or abstentions here."""
    states = {x['start'],y['start']}
    if not states<=set(STATES[:2]):
        return 'unresolved'
    if len(states)==1:
        return 'same_state'
    if 'neither' in (x['paths'][m],y['paths'][m]):
        return 'missing_path'
    ready,wrong = (x,y) if x['start']=='ready' else (y,x)
    return ('must_switch' if ready['paths'][m]=='wait_only' and wrong['paths'][m]=='retry_only'
            else 'other_feasible')


def axis(pairs,m):
    groups = {g:dict(n=0,both_finished=0) for g in GROUPS}
    counts = dict(wait_on_ready=0,retry_on_wrong=0,both_choices=0,both_routes=0,
                  both_finished=0,choices_routes_and_finishes=0)
    for (x,a),(y,b) in pairs:
        group = category(x,y,m)
        both = a[m] and b[m]
        groups[group]['n'] += 1
        groups[group]['both_finished'] += both
        if group!='must_switch':
            continue
        ready,wrong = (a,b) if x['start']=='ready' else (b,a)
        wait,retry = ready['first']=='false',wrong['first']=='true'
        routes = a['second_ok'] and b['second_ok']
        counts['wait_on_ready'] += wait
        counts['retry_on_wrong'] += retry
        counts['both_choices'] += wait and retry
        counts['both_routes'] += routes
        counts['both_finished'] += both
        counts['choices_routes_and_finishes'] += wait and retry and routes and both
        # Do not generalize the prescribed-destination controls to off-route completions.
        need(not routes or both==(wait and retry),'on-route pair contradicts the measured controls')
    n = groups['must_switch']['n']
    return dict(pairs=len(pairs),both_finished=sum(g['both_finished'] for g in groups.values()),groups=groups,
                required=dict(n=n,counts=counts,rates={k:v/n if n else None for k,v in counts.items()}))


def key(x):
    return x['slot'],x['initial'],x['goal']


def summarize(references,observed):
    controls = {key(x):x for x in references}
    live = {key(a):a for a in observed}
    slots = sorted({s for s,_,_ in controls})
    need(slots and len(controls)==len(references)==len(observed) and
         set(live)==set(controls)=={(s,b,g) for s in slots for b in GOALS for g in GOALS},'incomplete square')
    cells = {k:(x,live[k]) for k,x in controls.items()}
    for x,a in cells.values():
        need(x['start'] in STATES and a['first'] in ('false','true','INVALID') and
             type(a['second_ok']) is type(a['second_invalid']) is bool and
             not (a['first']=='INVALID' and a['second_invalid']) and
             all(type(a[m]) is bool and x['paths'][m] in AVAILABLE for m in OUTCOMES),'invalid control or answer')
        if a['first']=='INVALID' or a['second_invalid']:
            need(not a['second_ok'] and not any(a[m] for m in OUTCOMES),'success after refusal')
        if a['second_ok']:
            selected = 'retry_only' if a['first']=='true' else 'wait_only'
            need(all(a[m]==(x['paths'][m] in ('either',selected)) for m in OUTCOMES),
                 'on-route result contradicts controls')
    fixed_goal = [[cells[s,b,g] for b in GOALS] for s in slots for g in GOALS]
    fixed_rgb = [[cells[s,b,g] for g in GOALS] for s in slots for b in GOALS]
    need(all(x['text']==y['text'] and x['images']!=y['images'] and x['prefix']!=y['prefix']
             for (x,_),(y,_) in fixed_goal) and
         all(x['text']!=y['text'] and x['images']==y['images'] and x['prefix']==y['prefix']
             for (x,_),(y,_) in fixed_rgb),'axes changed')
    outcomes = {}
    for m in OUTCOMES:
        counts = {k:sum(x['paths'][m]==k for x in references) for k in AVAILABLE}
        outcomes[m] = dict(paths=counts,finished=sum(a[m] for a in observed),
                           fixed_instruction=axis(fixed_goal,m),fixed_images=axis(fixed_rgb,m))
    return dict(schema='rua-required-switch-v1',resets=len(slots),positions=len(references),
                controls=pin([controls[k] for k in sorted(controls)]),
                invalid_first=sum(a['first']=='INVALID' for a in observed),
                invalid_second=sum(a['second_invalid'] for a in observed),outcomes=outcomes)


def verified(panel,rows):
    """After the original host/worker verification. Not a new way to admit incomplete runs."""
    need(panel in ('dev','transfer'),'requires a complete participant panel')
    roster,bank = host.v1.p.public(),audit300.reference()
    ids = host.v1.PANELS[panel]
    need(pin(roster)==host.v1.ROSTER and len(rows)==len(ids),'wrong roster or missing trials')
    controls,observed = [],[]
    for i,r in zip(ids,rows,strict=True):
        q,doc = roster[i],r['receipt']
        need(i==r['index'] and host.api.verify(r['registration'],doc) and
             all(q[k]==r['registration'][k] for k in ('goal','initial','objects')) and
             doc['decisions'][0]['rgb']==q['rgb'] and doc['returns'][0]['end']['state']==q['handback'] and
             r['physical']==r['replay']['physical'] and
             r['replay']['images']==[d['packet'] for d in doc['decisions']],'unverified first hand-back')
        offset = 4*(i//2)
        paths = bank[offset:offset+4]
        need(all(v['physical']['commands'][0]==q['prefix'] for v in paths),'wrong first commands')
        controls.append(reference(q,host.control(q,r,paths)))
        values,flags = readout(r)
        observed.append(dict(slot=q['slot'],initial=q['initial'],goal=q['goal'],first=values[0],
                             second_invalid=len(values)==2 and values[1]=='INVALID',**flags))
    return dict(panel=panel,ledger=pin(rows),**summarize(controls,observed))


def render(card):
    lines = [f"{card['panel']}: {card['positions']} positions, {card['resets']} resets"]
    for m,result in card['outcomes'].items():
        for axis_name in ('fixed_instruction','fixed_images'):
            x = result[axis_name]
            row = x['required']
            counts,n = row['counts'],row['n']
            def show(k):
                return f'{counts[k]}/{n}' if n else 'NA (no qualifying pair)'
            lines.append(f"{m} {axis_name}: both finished {x['both_finished']}/{x['pairs']}; "
                         f"required switch: choices {show('both_choices')}, "
                         f"routes {show('both_routes')}, full {show('choices_routes_and_finishes')}")
    return '\n'.join(lines)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',type=Path,required=True,help='complete 301 or 305 host ledger.json')
    parser.add_argument('--plan',required=True,help='separately trusted SHA-256 at freeze')
    parser.add_argument('--text',action='store_true')
    args = parser.parse_args()
    result = verified(*external(args.ledger,args.plan))
    print(render(result) if args.text else json.dumps(result,indent=2,allow_nan=False,sort_keys=True))
