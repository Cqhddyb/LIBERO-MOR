"""Read complete transfer cohorts only. A block is a transport unit, not a ranking unit."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import receive332 as receive
from receive332 import b, pin, need, large, score300
import check332
import pairs330 as pairs
import vla_diag_rua_decision_limits as limits
import vla_diag_rua_live_card as live

H = b.h
OP = b.r.reference.opportunities
METRICS = OP.METRICS
AXES = ('fixed_goal','fixed_observation')
READS = ('location_correct','intent_correct','both_readouts_correct','both_wrong_action_correct')


def sealed_index(doc,seal):
    need(type(doc) is dict and set(doc)=={'schema','participant','parent','receipts'} and pin(doc)==seal
         and doc['schema']=='transfer-index-v1','untrusted transfer index')
    label = doc['participant']
    need(label in b.PEERS and doc['parent']==pin(b.parent(label)),'unknown participant or parent')
    seals = doc['receipts']
    need(type(seals) is list and len(seals)==40 and all(H.valid(x) for x in seals) and len(set(seals))==40,
         'only a complete, unique set of 40 receipt hashes is admissible')
    return label


def load(folder,index,seal):
    label = sealed_index(index,seal)
    rows,calls,reports = [],[],[]
    for k,digest in enumerate(index['receipts']):
        path = folder/f'{label.lower()}-{k:02d}'
        batch = large.read(path)
        report = receive.receive(*batch,pin(b.plan_for(label,k)),digest)
        large.public.verify(report,path/'report.json')
        rows.extend(batch[0]['records'])
        calls.extend(batch[1]['calls'])
        reports.append(report)
    need([r['index'] for r in rows]==list(range(640)),'positions must be present once in source order')
    return rows,calls,reports


def grants_and_cost(rows,calls,reports):
    grants = live.handbacks(rows)
    clocks = live.clocks(rows,b.pilot.fresh.PROFILE)
    totals = lambda key:sum(r[key] for r in reports)
    traffic = b.bridge.verify(rows,[event for r in rows for event in r['events']],b.parent(reports[0]['participant'])['config'])
    service = sum(c['local_ns'] for c in calls)
    need(grants['positions']==640 and grants['issued']*280==totals('ticks') and
         clocks['simulated']['total']==totals('sim_ns') and
         clocks['inside_elapsed']['control']['total']==totals('control_wall_ns') and
         clocks['inside_control']['blocked']['total']==totals('wait_ns')==traffic['host_wait_ns'] and
         traffic['peer_exchange_within_wait_ns']==sum(r['calls']['exchange_ns'] for r in reports) and
         service==sum(r['calls']['service_within_exchange_ns'] for r in reports) and
         len(calls)==traffic['peer_calls']==1920-grants['first_invalid'],'time or grant totals differ')
    repeated = {}
    for c in calls:
        value = pin(dict(c,local_ns=0))
        need(repeated.setdefault(c['question'],value)==value,'inconsistent repeated inference across blocks')
    phases = {k:sum(r['intervals_ns'][k] for r in reports) for k in reports[0]['intervals_ns']}
    return dict(grants=grants,clocks=clocks,adapter=traffic,service_within_exchange_ns=service,
                distinct_calls=len(repeated),repeated_calls=len(calls)-len(repeated),block_intervals_ns=phases)


def required(tab):
    cells = {key:OP.paths(key[2],key[1],arms) for key,arms in tab.items()}
    base = OP.summarize(tab)['pairs']
    result = {}
    for axis in AXES:
        groups = defaultdict(list)
        for key in tab:
            groups[key[0],key[1 if axis=='fixed_goal' else 2]].append(key)
        need(len(groups)==320 and all(len(group)==2 for group in groups.values()),'broken contrasts')
        result[axis] = {}
        for metric in METRICS:
            keep = [tuple(group) for group in groups.values() if
                    OP.category([cells[x] for x in group],metric)=='must_switch']
            need(len(keep)==base[axis][metric]['must_switch'],'control denominator mismatch')
            result[axis][metric] = keep
    return result


def both(flags,group,key):
    return all(flags[pos][key] for pos in group)


def answer_pattern(qs,reads,flags):
    # Location is goal blind. Collapse identical repeats for this one check, not for timing or success.
    seen = {}
    by_slot = defaultdict(dict)
    for q,call in zip(qs,reads,strict=True):
        loc = flags[q['slot'],q['goal'],q['initial']]
        val = (call['answer'],loc['location_scorable'],loc['location_correct'])
        need(call['name']=='location' and seen.setdefault(call['question'],val)==val and
             by_slot[q['slot']].setdefault(q['initial'],val)==val,'location drift under repeated input')
    need(len(seen)==320 and len(by_slot)==160 and all(set(x)==set(H.base.GOALS) for x in by_slot.values()),
         'missing or ambiguous observations')
    known = [list(v.values()) for v in by_slot.values() if all(x[1] for x in v.values())]
    need(len(known)==158 and sum(v[1] for v in seen.values())==318,'unconfirmed labels improperly resolved')
    counts = Counter(v[0] for v in seen.values())
    return dict(distinct=len(seen),answers={k:counts[k] for k in ('true','false','INVALID')},scorable=318,
                correct=sum(v[2] for v in seen.values()),both_resolved_resets=len(known),
                both_correct=sum(x[2] and y[2] for x,y in known),
                same_nonabstaining_answer=sum(x[0]==y[0]!='INVALID' for x,y in known))


def analyze(rows,tab,groups):
    need(len(rows)==len(tab)==640,'partial panel')
    records,flags,axes,cells = {},{},defaultdict(dict),[]
    qs,reads = [],[]
    for (q,t,_),row in zip(b.inputs(),rows,strict=True):
        key = q['slot'],q['goal'],q['initial']
        need(key not in records and row['index']==q['index'],'unregistered or duplicate position')
        arms = tab[key]
        state,values = records[key] = score300.flags(q,row,arms)
        event = row['events'][0]
        bits = b.pilot.first_readouts(q,state,event)
        need(values['first_ok']==(bits['both_readouts_correct'] or bits['both_wrong_action_correct']),
             'command does not follow readings')
        flags[key] = dict(values,**bits)
        qs.append(q)
        reads.append(event['calls'][0])
        _,surface,obj1,obj2 = t['scene'].split('--')
        for axis in ('surface:'+surface,'objects:'+obj1+'--'+obj2):
            axes[axis][key] = records[key]
        doc = row['receipt']
        cells.append(((key[0],key[2],key[1]),H.instruction(q['objects'],q['goal']),tuple(q['rgb']),arms,
                      [d['value'] for d in doc['decisions']],doc['outcome']))
    need(len(axes)==48 and set(records)==set(tab),'incomplete surface or object coverage')
    score = score300.summarize(records)
    by_group = {k:live.diagnosis(score300.summarize(v)) for k,v in sorted(axes.items())}
    first = {k:sum(v[k] for v in flags.values()) for k in (*READS,'location_scorable','invalid_location',
                                                            'invalid_intent','both_valid_and_resolved')}
    need(first['location_scorable']==636,'position denominator drift')
    first['distinct'] = answer_pattern(qs,reads,flags)
    first['strict_with_two_right'] = sum(v['strict'] and v['both_readouts_correct'] for v in flags.values())
    first['strict_with_two_wrong'] = sum(v['strict'] and v['both_wrong_action_correct'] for v in flags.values())
    loss = {m:limits.summarize(cells,m)['partition'] for m in METRICS}
    need(all(loss[m]['finished']==score['total'][m] for m in METRICS),'first lost option and endpoint differ')
    switches = {}
    for axis,split in groups.items():
        switches[axis] = {m:dict(n=len(sub),**{k:sum(both(flags,g,k) for g in sub)
                          for k in ('first_ok','command_ok',m,'correct_'+m)}) for m,sub in split.items()}
    return dict(first=first,summary=live.diagnosis(score),score=score,by_group=by_group,
                first_lost=loss,required=switches),flags


def aligned_calls(x,y,field):
    need(all(type(i) is int and 0<=i<640 for grid in (x,y) for i,k in grid),'out-of-panel call')
    counts,answers = Counter(),Counter()
    duration = [0,0]
    for block in range(40):
        ids = b.r.ids(block)
        def subset(grid):
            return {(i%16,field):grid[i,field] for i in ids if (i,field) in grid}
        piece = pairs.matched(subset(x),subset(y),field)
        counts.update(piece['partition'])
        answers.update(piece['matched_answers'])
        if piece['matched_service_ns']:
            for i in range(2):
                duration[i] += piece['matched_service_ns'][i]
    need(sum(counts.values())==640 and sum(answers.values())==counts['same_input'],'bad call strata')
    return dict(partition=dict(counts),matched_answers=dict(answers),
                matched_service_ns=duration if counts['same_input'] else None)


def comparison(small,large_side,groups):
    a,x,left = small
    z,y,right = large_side
    need((a['participant'],z['participant'])==('2B','8B') and set(x)==set(y) and len(x)==640,'wrong direction')
    fields = (*READS,'first_ok','second_ok','command_ok','invalid_first','invalid_second','retry',*METRICS)
    changes = {}
    for k in fields:
        eligible = [pos for pos in x if k!='location_correct' or x[pos]['location_scorable']]
        changes[k] = pairs.transition((x[pos][k],y[pos][k]) for pos in eligible)
        for subject,side in ((a,'small'),(z,'large')):
            expected = subject['first'] if k in READS else subject['score']['total']
            need(changes[k][side]==expected[k],'individual totals changed')
    switches = {axis:{m:pairs.transition((both(x,g,'correct_'+m),both(y,g,'correct_'+m)) for g in sub)
                      for m,sub in items.items()} for axis,items in groups.items()}
    for axis,split in switches.items():
        for m,row in split.items():
            for subject,side in ((a,'small'),(z,'large')):
                need(row[side]==subject['required'][axis][m]['correct_'+m],'switch counts changed')
    calls = {f:aligned_calls(left,right,f) for f in ('location','intent','second_to_basket')}
    return dict(schema='transfer-paired-v1',direction=['2B','8B'],reports=[pin(a),pin(z)],changes=changes,
                required_both_commands_and_completed=switches,calls=calls)


def participant(folder,index,seal,tab,groups):
    rows,calls,reports = load(folder,index,seal)
    costs = grants_and_cost(rows,calls,reports)
    body,flags = analyze(rows,tab,groups)
    card = dict(schema='transfer-report-v1',participant=index['participant'],index=seal,
                parent=index['parent'],controls=receive.CONTROLS,**costs,**body)
    return card,flags,pairs.call_grid(dict(records=rows),dict(calls=calls))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--index',required=True,type=Path)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--large-index',type=Path)
    cli.add_argument('--large-seal')
    cli.add_argument('--verify',type=Path)
    args = cli.parse_args()
    need((args.large_index is None)==(args.large_seal is None),'provide both second index and seal')
    check332.verify()
    tab = b.r.reference.card.grid(receive.reference())
    groups = required(tab)
    def subject(path,digest):
        doc = json.loads(path.read_bytes(),object_pairs_hook=b.wire.strict_object)
        return participant(args.folder,doc,digest,tab,groups)
    first = subject(args.index,args.seal)
    result = first[0] if args.large_index is None else comparison(first,subject(args.large_index,args.large_seal),groups)
    if args.verify:
        large.public.verify(result,args.verify)
    print(b.wire.encode(result).decode())


if __name__=='__main__':
    main()
