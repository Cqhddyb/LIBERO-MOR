"""Explain, never replace, the strict four-cell results. Read previously verified paths only."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import roster334 as r
from crossed334 import design, score, save, load, pin, require
sys.path.insert(0,str(r.SHARED/'codex-311-rua-live-interface-pairs'))
import audit311 as archive

PLAN = '5e43b594e473f9f9e6f946f3e2e3c109d983b42767e34fc268b6e37a042e379f'
EVENTS = '3e436fea8dabe310c6574ed7111ab6f4d5bfebc050fbce88e043ec4fbc1043fc'
CARD = '57487626c0a1efbd5c9124b3949bb9389bd85a4f5574ef9dd93babb2318a853a'
ARMS = ('keep','reroute_b','regrasp_a','both')
STAGES = ('no_confirmed_grasp','grasp_only','lift_only','carry')
STATES = ('ready','wrong_bin','unresolved')


def classify(stamps,contact):
    require(len(contact)==280 and len(stamps)==3,'not a full retry segment')
    first = contact.find('333')
    require(stamps[0]==(None if first<0 else first+3),'incorrect initial two-finger event')
    times = [x for x in stamps if x is not None]
    require(stamps==sorted(times)+[None]*(3-len(times)) and
            all(type(t) is int and 3<=t<=280 and contact[t-3:t]=='333' for t in times),
            'out-of-order or unconfirmed event')
    return STAGES[len(times)]


def explain(q,live,paths,flat):
    require([x['ticket']['arm'] for x in paths]==list(ARMS) and q['index']==live['index'] and
            all(x['ticket']['slot']==q['slot'] and x['ticket']['branch']==q['initial'] and
                x['replay']==pin(x['physical']) for x in paths),'wrong physical controls')
    # Independent ten-tick reader from the original post-step masks, not a verdict supplied by the agent.
    flags = [archive.recount300.physical(x,q['goal']) for x in paths]
    d = live['receipt']
    control = archive.named.app.control(q,live,paths)
    for k,v in zip(ARMS,flags,strict=True):
        require(all(control[k][m]==v[m] for m in ('start','strict','witnessed','low_impact')), 'control disagreement')
    values = [a['value'] for a in d['decisions']]
    require(len(values)==2 and values[0]=='true' and flat['retry'] is True,'different first action')
    valid = values[1]!='INVALID'
    route_ok = valid and (values[1]=='true')==(q['goal']=='ap-br')
    require(flat['valid']==valid and flat['route_ok']==route_ok,'unmatched route')
    # The first two blocks are identical under both possible second destinations. An invalid
    # second answer did not execute B: it has no paired end outcome even when A was observed.
    retry = paths[2]['physical']
    target = paths[2]['ticket']['scene'].split('--')[2]+'_1'
    masks = retry['streams']['fingers']
    stage = classify(retry['events'][1],masks[target][280:560])
    atoms = retry['streams']['atoms']
    a = q['goal'].split('-')[0]
    def held(atom,end):
        return all(int(x)&1 for x in atoms[atom][end-10:end]) and all(x[end-10:end]=='0'*10 for x in masks.values())
    first = {key for key in ('ap','ar') if held(key,280)}
    state = 'ready' if first=={a} else 'wrong_bin' if len(first)==1 else 'unresolved'
    other = flags[2]['start']
    require(state==(other if other in STATES[:2] else 'unresolved') and
            held(a,560)==control['regrasp_a']['a560'] and
            all(control[arm]['second_carry_a']==(stage=='carry') for arm in ARMS[2:]),'retry evidence conflict')
    continuous = all(int(x)&1 for x in atoms[a][280:560])
    record = dict(state=state,valid=valid,route_ok=route_ok,stage=stage,unsupported=retry['modes'][1]=='unsupported',
                  uninterrupted_predicate=continuous,a560=held(a,560),a840=None,strict=None,wait=None,witnessed=None,
                  retained=False,recovered=False)
    if not valid:
        require(d['arm'] is None and len(d['returns'])==2 and not flat['strict'],'invented final block')
        return record
    # Holding the *executed* B route fixed differs from supplying the user-requested B route.
    change = int((values[1]=='true')!=(q['initial']=='ap-br'))
    require(d['arm']==ARMS[2+change] and len(d['returns'])==3,'wrong executed route')
    wait,actual = flags[change],flags[2+change]
    y = d['outcome']
    require(all(actual[m]==flat[m]==y[m] for m in ('strict','witnessed','low_impact')) and
            (y['second_grip_a'],y['second_lift_a'],y['second_carry_a'])==tuple(STAGES.index(stage)>j for j in range(3)),
            'participant evidence drift')
    return dict(record,a840=y['a840'],strict=actual['strict'],wait=wait['strict'],witnessed=actual['witnessed'],
                retained=(state=='ready' and stage!='carry' and y['a560'] and y['a840'] and
                          wait['strict'] and actual['strict']),
                recovered=(state=='wrong_bin' and stage=='carry' and actual['witnessed'] and not wait['strict']))


def counts(rows):
    by_state = {}
    for state in STATES:
        subset = [x for x in rows if x['state']==state]
        valid = [x for x in subset if x['valid']]
        stages = Counter(x['stage'] for x in subset)
        by_state[state] = dict(n=len(subset),completed=len(valid),invalid=len(subset)-len(valid),
                               off_route=sum(not x['route_ok'] for x in valid),stages={k:stages[k] for k in STAGES},
                               gain=sum(x['strict'] and not x['wait'] for x in valid),
                               loss=sum(x['wait'] and not x['strict'] for x in valid),
                               both=sum(x['strict'] and x['wait'] for x in valid),
                               neither=sum(not x['strict'] and not x['wait'] for x in valid),
                               **{k:sum(x[k] is True for x in subset) for k in ('a560','a840','strict','wait','witnessed',
                                  'retained','recovered','uninterrupted_predicate','unsupported')})
    require(sum(a['n'] for a in by_state.values())==len(rows),'lost a position')
    return dict(positions=len(rows),by_initial=by_state)


def units(rows,blocks):
    idx = {k for _,i,j in blocks for k in (i,j)}
    ids = [k for i in sorted(idx) for k in rows[i]['ids']]
    require(len(ids)==len(set(ids)),'repeated position')
    return dict(rectangles=len(blocks),object_pairs=len({a for a,_,_ in blocks}),distinct_rows=len(idx),
                resets=len({rows[i]['reset'] for i in idx}),positions=len(ids),
                max_reuse=max(Counter(k for _,i,j in blocks for k in (i,j)).values(),default=0)),ids


def build():
    plan,events,card = [load(HERE/('rua-'+s)) for s in ('plan.json.gz','events.json.gz','card.json')]
    require(pin(r.rua())==PLAN and pin(score(plan,events,PLAN,EVENTS))==pin(card)==CARD,'wrong source panel')
    rows = plan['rows']
    blocks,_ = design(plan,PLAN)
    source = archive.named.read('transfer.json.gz')
    previous = archive.named.report('transfer',source)
    require(pin(previous)==pin(archive.named.read('transfer-card.json')),'original participant audit failed')
    archive.recount309.independent('transfer',source,previous)
    live = source['submission']['records']
    require(pin(live)==events['sources']['named'],'not the original named participant')
    _,_,bank = archive.recount300.inputs('transfer')
    traces = {}
    for j,(q,x) in enumerate(zip(r.questions.public()[16:],live,strict=True)):
        start = j//2*4
        key = q['question']
        traces[key] = explain(q,x,bank[start:start+4],events['peers']['named'][key])
    require(len(traces)==584 and set(traces)==set(events['peers']['named']),'incomplete positions')
    def members(i):
        return [traces[k] for k in rows[i]['ids']]
    def mixed(i):
        return any(x['retained'] for x in members(i)) and any(x['recovered'] for x in members(i))
    def stable(i):
        return mixed(i) and all(not x['retained'] or x['uninterrupted_predicate'] for x in members(i))
    full = [(a,i,j) for a,i,j in blocks if all(x['strict'] for x in members(i)+members(j))]
    size,ids = units(rows,full)
    require(len(full)==card['metrics']['strict']['matched']['right_only']==83,'different cohort')
    opportunity = {}
    for m,v in card['metrics'].items():
        eligible = [(a,i,j) for a,i,j in blocks if all(events['required'][k][m] is not None for k in (i,j))]
        require(len(eligible)==v['switch']['required_on_both'],'eligibility mismatch')
        opportunity[m] = units(rows,eligible)[0]
    return dict(plan=PLAN,ledger=EVENTS,card=CARD,source=pin(live),trace=pin(traces),
                all_positions=counts(list(traces.values())),opportunity=opportunity,
                four_strict=dict(units=size,unique=counts([traces[k] for k in ids]),
                                 mixed_both=sum(mixed(i) and mixed(j) for _,i,j in full),
                                 mixed_uninterrupted_both=sum(stable(i) and stable(j) for _,i,j in full)),
                new_decisions=0,new_rollouts=0)


if __name__=='__main__':
    require(sys.argv[1:] in (['--write'],['--verify']),'use --write or --verify')
    result = build()
    path = HERE/'trace.json'
    if sys.argv[1:]==['--write']:
        save(path,result)
    require(pin(load(path))==pin(result),'amended trace')
    print(pin(result),result)
