"""Join independent controller, bridge, hand-back, camera, replay and outcome evidence."""
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import plan309 as p
from plan309 import pin, sha, need, skill, wire, app, worker
import host309
import score300 as base

GATE = '353c5e62e5c12b4c0bd8c52c1604b830ef5cfb77343466fb61a4e1a1fd5ed8bf'


def read(name):
    data = (HERE/name).read_bytes()
    if name.endswith('.gz'):
        data = gzip.decompress(data)
    return json.loads(data,object_pairs_hook=wire.strict_object)


def order(panel):
    gate = read('gate.json')
    need(pin(worker.gate(gate['checks']))==pin(gate)==GATE,'invalid synthetic gate')
    prior = GATE if panel=='dev' else pin(read('dev.json.gz'))
    return host309.order(panel,gate['anchor'],sha(p.SOURCES['worker309.py']),p.DEPLOY,prior)


def link(rows,routes,calls):
    expected = {(r['index'],d['field']):(app.api.validate(r['registration']),d)
                for r in rows for d in r['receipt']['decisions']}
    remaining = set(expected)
    need(len(expected)==len(routes)==len(calls),'wrong route or reply count')
    seen = {}
    for event,c in zip(routes,calls,strict=True):
        worker.check(c)
        i,field = event['index'],event['field']
        need(type(i) is int and (i,field) in remaining and
             (field==skill.FIELDS[0] or (i,skill.FIELDS[0]) not in remaining),'late or repeated route')
        remaining.remove((i,field))
        user,d = expected[i,field]
        text = skill.prompt(user,field)
        question = skill.key(text,d['rgb'])
        j = skill.FIELDS.index(field)
        need(c['question']==question and c['prompt']==sha(text.encode()) and c['stage']==j and
             skill.translate(j,c['action'])==d['value'] and d['wait_ns']>=c['local_ns'] and
             pin(event)==pin(dict(index=i,field=field,host=d['question'],original=d['packet'],reply=d['reply'],
                                  question=question,action=c['action'],packet=c['packet'])),'crossed or changed reply')
        stable = pin(dict(c,local_ns=0))
        need(seen.setdefault(question,stable)==stable,'inconsistent response to same input')
    need(not remaining,'missing action')
    return dict(calls=len(calls),distinct=len(seen),compute_ns=base.stats([c['local_ns'] for c in calls]))


def tail_score(data,auth):
    """Never pass a partial ledger to the complete-panel score or fill in missing sessions."""
    plan,rows = auth['plan'],data['records']
    need(pin(auth)==pin(order('dev')) and set(data)=={'plan','records','digest'} and pin(data['plan'])==pin(plan)
         and pin(rows)==data['digest'] and [r['index'] for r in rows]==auth['unissued']==list(range(4,16)),
         'not the unissued complement')
    app.check_plan(plan,pin(plan))
    public = app.v1.p.public()
    need(pin(public)==plan['roster'],'unexpected tickets')
    bank = base.audit.reference()
    records,cameras = {},[]
    for i,r in zip(auth['unissued'],rows,strict=True):
        q = public[i]
        app.v1.validate(q,plan,r)
        cameras.append(app.verify_camera(r))
        first = 4*(i//2)
        controls = app.control(q,r,bank[first:first+4])
        records[q['slot'],q['goal'],q['initial']] = base.flags(q,r,controls)
    card = base.summarize(records)
    count = card['total']
    timing = base.timing(rows,dict(calls=[]))
    timing.update(renderer_close_ns=base.stats([r['camera']['close_ns'] for r in rows]),
                  camera_including_close_ns=base.stats(cameras))
    questions = sum(len(r['receipt']['decisions']) for r in rows)
    return dict(profile=app.PROFILE,panel='dev-unissued-only',plan=pin(plan),positions=len(rows),digest=pin(rows),
                scheduled=16,missing_host_positions=[0,1,2,3],full_score=None,
                possible_full_counts={k:[count[k],count[k]+4] for k in base.OUTCOMES},
                ticks=sum(r['replay']['ticks'] for r in rows),questions=questions,
                grants=sum(len(r['receipt']['returns']) for r in rows),timing=timing,
                primary_camera=dict(contexts=len(rows),productions=2*questions,hits=0),score=card)


def report(panel,doc):
    auth = order(panel)
    need(set(doc)=={'order','gate','calls','routes','submission'} and pin(auth)==pin(doc['order']) and
         pin(worker.gate(doc['gate']['checks']))==pin(doc['gate']) and
         doc['gate']['anchor']==auth['peer']['anchor'],'unexpected panel, gate or worker')
    data = doc['submission']
    result = tail_score(data,auth) if 'unissued' in auth else app.score(data,pin(auth['plan']))
    rows = data['records']
    worker_data = link(rows,doc['routes'],doc['calls'])
    blocks = skill.handbacks(rows)
    need(blocks['issued']==result['grants'] and result['questions']==worker_data['calls'],'unaccounted delivery')
    t = result['score']['total']
    # Same second destination, holding the first object instead of retrying. Invalid actions have no such path.
    intact = lost = 0
    bank = base.audit.reference()
    for row in rows:
        q = app.v1.p.public()[row['index']]
        receipt = row['receipt']
        ds = receipt['decisions']
        if ds[0]['value']!='true' or receipt['arm'] is None:
            continue
        start = 4*(row['index']//2)
        paths = app.control(q,row,bank[start:start+4])
        hold = paths['keep' if (ds[1]['value']=='true')==(q['initial'][-1]=='r') else 'reroute_b']
        out = receipt['outcome']
        if hold['witnessed'] and not out['witnessed']:
            intact += int(out['strict'])
            lost += int(not out['strict'])
    need(intact+lost==t['retry_loss_witnessed'],'inconsistent retry trade-off')
    result['timing']['worker_per_call'] = worker_data['compute_ns']
    return dict(archive=pin(doc),controller=worker_data,handbacks=blocks,results=result,
                retry_witness_loss=dict(strict_retained=intact,strict_lost=lost))


if __name__=='__main__':
    panel,mode = sys.argv[1:]
    if mode=='plan':
        permit = order(panel)
        print(pin(permit),pin(permit['plan']),permit['plan']['identity'])
    else:
        need(mode=='verify','expected plan or verify')
        card = report(panel,read(panel+'.json.gz'))
        need(pin(card)==pin(read(panel+'-card.json')),'different report')
        print(pin(card),card['handbacks'],card['retry_witness_loss'])
