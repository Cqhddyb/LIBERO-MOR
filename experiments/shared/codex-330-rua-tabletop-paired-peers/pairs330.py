"""Join two independently checked CPU pilots. Later decisions may have different pictures."""
from collections import Counter, defaultdict
import audit330 as big
from audit330 import small, t, public, pin, need
import score300

OP = t.reference.opportunities


def transition(pairs):
    counts = Counter()
    for x,y in pairs:
        need(type(x) is type(y) is bool,'nonbinary pair')
        counts[x,y] += 1
    both,gain,loss,neither = (counts[key] for key in ((True,True),(False,True),(True,False),(False,False)))
    return dict(n=sum(counts.values()),small=both+loss,large=both+gain,both=both,gain=gain,loss=loss,
                neither=neither)


def call_grid(ledger,worker):
    calls = iter(worker['calls'])
    index = {}
    for row in ledger['records']:
        for event in row['events']:
            for req in event['calls']:
                cell = row['index'],req['name']
                call = next(calls,None)
                need(cell not in index and call and call['question']==req['question'],'lost worker call')
                index[cell] = call
    need(next(calls,None) is None,'extra worker record')
    return index


def matched(left,right,field):
    counts = dict(neither_asked=0,only_small=0,only_large=0,different_input=0,same_input=0)
    answers = Counter()
    service = [0,0]
    for i in range(16):
        x,y = left.get((i,field)),right.get((i,field))
        if x is None or y is None:
            key = 'only_small' if y is None else 'only_large'
            counts['neither_asked' if x is y else key] += 1
        elif x['packet']!=y['packet']:
            need(x['prompt']==y['prompt'] and x['question']!=y['question'],'different instructions or encoding')
            counts['different_input'] += 1
        else:
            need(all(x[k]==y[k] for k in ('question','prompt','token_digest','input_tokens')),
                 'same packet but different model inputs')
            counts['same_input'] += 1
            answers[x['answer']+'->'+y['answer']] += 1
            service[0] += x['local_ns']
            service[1] += y['local_ns']
    need(sum(counts.values())==16 and (field=='second_to_basket' or counts['same_input']==16),
         'incomplete or unequal first inputs')
    return dict(positions=16,partition=counts,matched_answers=dict(answers),
                matched_service_ns=service if counts['same_input'] else None)


def per_position(ledger,tab):
    rows = {}
    for (q,_,_),row in zip(t.inputs(),ledger['records'],strict=True):
        key = q['slot'],q['goal'],q['initial']
        state,values = score300.flags(q,row,tab[key])
        first = t.first_readouts(q,state,row['events'][0])
        need(first['location_scorable'] and key not in rows,'unmatched or unresolved pilot')
        rows[key] = dict(values,**first)
    need(set(rows)==set(tab),'incomplete panel')
    return rows


def outcomes(left,right,hosts,tab):
    positions = {}
    for k in ('location_correct','intent_correct','both_readouts_correct','both_wrong_action_correct',
              'first_ok','second_ok','command_ok','retry','invalid_first','invalid_second',*OP.METRICS):
        value = transition((left[pos][k],right[pos][k]) for pos in tab)
        for label,host in zip(('small','large'),hosts,strict=True):
            expected = host['first'] if k in host['first'] else host['score']['total']
            need(value[label]==expected[k],'different original position total')
        positions[k] = value
    groups = defaultdict(list)
    for key in tab:
        groups[key[:2]].append(key)
    need(len(groups)==8 and all({k[2] for k in keys}==set(OP.GOALS) for keys in groups.values()),
         'unmatched starting directions')
    switches = {}
    for m in OP.METRICS:
        required = [g for g in groups.values() if OP.category([OP.paths(k[2],k[1],tab[k]) for k in g],m)
                    =='must_switch']
        switches[m] = {}
        for field,criterion in [('both_first_correct','first_ok'),('both_commands_correct','command_ok'),
                                ('both_completed',m),('both_correct_and_completed','correct_'+m)]:
            result = transition(tuple(all(v[k][criterion] for k in g) for v in (left,right)) for g in required)
            for label,host in zip(('small','large'),hosts,strict=True):
                row = host['switches']['fixed_goal'][m]
                need(result['n']==row['physical']['must_switch'] and result[label]==row[field],
                     'opportunity or participant count changed')
            switches[m][field] = result
    return positions,switches


def other(card):
    report = card['participant']
    host = report['host']
    return dict(joined=pin(card),host_ledger=host['seal'],worker=card['worker'],grants=host['grants'],
                calls=card['calls'],sim_ns=host['timing']['sim']['total'],
                wall_ns=host['timing']['control_wall']['total'],host_wait_ns=host['adapter']['host_wait_ns'],
                camera_including_close_ns=host['timing']['camera_including_close_ns']['total'],
                earliest={m:r['partition'] for m,r in report['decisions']['outcomes'].items()})


def compare(source,target,small_seal,large_seal,small_anchor,large_anchor):
    a = small.report(*source,small_seal,small_anchor)
    b = big.report(*target,large_seal,large_anchor)
    need(a['seal']!=b['seal'] and a['participant']['participant']!=b['participant']['participant'],
         'same subject')
    x,y = [call_grid(*args[:2]) for args in (source,target)]
    evidence = {k:matched(x,y,k) for k in ('location','intent','second_to_basket')}
    bank = t.panel.read(t.panel.CONTROL/'pilot.json.gz')
    need(pin(bank)==t.panel.SEALED,'pilot reference changed')
    tab = t.reference.card.grid(bank)
    positions,switches = outcomes(per_position(source[0],tab),per_position(target[0],tab),
                                   [c['participant']['host'] for c in (a,b)],tab)
    return dict(schema='rua-cpu-supervisors-paired-v1',direction=['2B','8B'],positions=16,resets=4,
                reference=t.panel.SEALED,small=other(a),large=other(b),calls=evidence,position_pairs=positions,
                same_instruction_required=switches)
