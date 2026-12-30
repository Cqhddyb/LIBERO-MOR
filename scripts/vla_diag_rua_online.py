"""Freeze, execute or independently score the two-return RUA interface from a checkout."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments'/'shared'
HERE = SHARED/'codex-301-rua-live-entry'
LIVE = SHARED/'codex-300-rua-live-split'
sys.path[:0] = list(map(str,(HERE,LIVE,ROOT/'scripts',ROOT)))
import json
import plan300 as p
from plan300 import h,api,pin,need,wire
import selftest301 as fixture

SCHEMA = 'rua-live-submission-v1'
ROSTER = '6aa027a73ea36d866242928a075866aceb8075acd79cd20071e074cae3c6ef5a'
PANELS = {'selftest':range(4),'dev':range(16),'transfer':range(16,600)}


def read(path):
    raw = path.read_bytes()
    x = json.loads(raw,object_pairs_hook=wire.strict_object)
    need(raw==wire.encode(x)+b'\n','non-canonical receipt')
    return x


def read_next_question(packet):
    import base64
    obj = json.loads(packet,object_pairs_hook=wire.strict_object)
    rgb = base64.b64decode(obj['rgb'],validate=True)
    need(set(obj)=={'text','rgb'} and len(rgb)==2*h.SIZE,'invalid packet')
    return h.question(obj['text'],[h.sha(rgb[:h.SIZE]),h.sha(rgb[h.SIZE:])])


def protocol():
    files = [Path(__file__),HERE/'host301.py',HERE/'selftest301.py',LIVE/'plan300.py',LIVE/'physical300.py',
             LIVE/'run300.py',*(Path(k.__file__) for k in (api,h,h.base,h.judge,api.camera,wire))]
    return pin({f.name:h.sha(f.read_bytes().replace(b'\r\n',b'\n')) for f in files})


def make_plan(panel,identity,program):
    need(panel in PANELS and all(h.valid(v) for v in (identity,program)),'missing identity or worker hash')
    need((panel=='selftest')==(identity==pin(['test',SCHEMA])) and
         (panel=='selftest')==(program==h.sha(Path(fixture.__file__).read_bytes().replace(b'\r\n',b'\n'))),
         'reserved self-test identity')
    return dict(schema=SCHEMA,protocol=protocol(),roster=ROSTER,panel=panel,identity=identity,program=program,
                ids=list(PANELS[panel]),hz=20,boundaries=[280,560,840],timeout_s=120)


def freeze(panel,identity,worker):
    if panel=='selftest':
        need(identity is worker is None,'the self-test cannot run a participant')
        return make_plan(panel,pin(['test',SCHEMA]),h.sha(Path(fixture.__file__).read_bytes().replace(b'\r\n',b'\n')))
    need(worker is not None and worker.is_absolute() and worker.resolve(strict=True)==worker and worker.is_file(),
         'an absolute path to a trusted executable is required')
    return make_plan(panel,identity,h.sha(worker.read_bytes()))


def registration(plan,q,state):
    need(h.valid(state) and q['index'] in plan['ids'],'unregistered session')
    session = pin([SCHEMA,pin(plan),q])
    return dict(session=session,profile=pin(plan),state=state,chain=pin(['chain',session]),
                objects=list(q['objects']),initial=q['initial'],goal=q['goal'])


def validate(q,plan,row):
    reg,doc = row['registration'],row['receipt']
    i = row['index']
    need(type(i) is int and i==q['index'] and pin(reg)==pin(registration(plan,q,reg['state'])) and
         api.verify(reg,doc) and type(row['elapsed_ns']) is type(row['reset_ns']) is int and
         row['elapsed_ns']>=row['reset_ns']+doc['wall_ns']+doc['judge_ns'] and row['reset_ns']>0,'invalid session')
    ds = doc['decisions']
    need(ds[0]['rgb']==q['rgb'] and ds[0]['question']==q['question'] and
         doc['returns'][0]['end']['state']==q['handback'] and h.valid(row['physical']) and
         pin(row['replay'])==pin(dict(ticks=len(doc['returns'])*280,physical=row['physical'],
                                      images=[d['packet'] for d in ds])),'wrong replay')
    for d in ds:
        need(h.sha(wire.encode(dict(answer=d['value'],question=d['question']))+b'\n')==d['reply'],
             'noncanonical answer')
    if plan['panel']=='selftest':
        need(tuple(d['value'] for d in ds)==fixture.STEPS[i],'self-test sequence changed')


def score(submission,lock):
    # The sealed reference bank is used only by this offline public reader, not during new rollouts.
    import audit300 as audit
    import score300 as scorecard
    plan,rows = submission['plan'],submission['records']
    name = plan['panel']
    need(pin(make_plan(name,plan['identity'],plan['program']))==pin(plan)==lock and
         set(submission)=={'plan','records','digest'} and pin(rows)==submission['digest'],'bad plan or ledger')
    roster = p.public()
    need(pin(roster)==ROSTER,'wrong hand-backs')
    bank = audit.reference()
    records = {}
    for i,row in zip(plan['ids'],rows,strict=True):
        q = roster[i]
        validate(q,plan,row)
        receipt = row['receipt']
        first = i//2*4
        panel = bank[first:first+4]
        h.base.crossed(panel)
        if receipt['arm'] is None:
            n = len(receipt['returns'])
            ref = panel[2 if receipt['decisions'][0]['value']=='true' else 0]['physical']
            proof = {k:ref[k][:n] for k in ('commands','states','ends')}
        else:
            proof = panel[h.base.ARMS.index(receipt['arm'])]['physical']
        need(pin(proof)==row['physical'] and proof['ends']==[g['end']['state'] for g in receipt['returns']],
             'actual execution did not match the controlled path')
        tab = {branch['ticket']['arm']:h.judge.adjudicate(q['goal'],h.judge.names(branch['ticket']['scene']),
               branch['ticket']['arm'],branch['physical']['streams'],branch['physical']['events'],
               branch['physical']['modes']) for branch in panel}
        need(pin(receipt['outcome'])==pin(tab.get(receipt['arm'])),'different verdict')
        records[q['slot'],q['goal'],q['initial']] = scorecard.flags(q,row,tab)
    clocks = scorecard.timing(rows,dict(calls=[]))
    # We cannot infer the external model's internal latency from the host wait time.
    clocks['worker_per_call'] = None
    return dict(panel=name,plan=lock,digest=pin(rows),positions=len(rows),timing=clocks,
                ticks=sum(row['replay']['ticks'] for row in rows),
                questions=sum(len(row['receipt']['decisions']) for row in rows),
                grants=sum(len(row['receipt']['returns']) for row in rows),
                score=None if name=='selftest' else scorecard.summarize(records))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action',required=True)
    commands.add_parser('demo',help='synthetic JSONL handshake, no simulator')
    make = commands.add_parser('freeze',help='create a new, private one-use plan directory')
    make.add_argument('--panel',choices=PANELS,required=True)
    make.add_argument('--identity',help='participant manifest SHA-256; exclude private paths')
    run = commands.add_parser('run',help='one authorized submission in the software physics environment')
    check = commands.add_parser('score',help='offline ledger audit and automatic card')
    check.add_argument('--ledger',type=Path,required=True)
    for cmd in (make,run):
        cmd.add_argument('--out',type=Path,required=True)
        cmd.add_argument('--worker',type=Path,help='absolute path to your trusted JSONL worker executable')
    for cmd in (run,check):
        cmd.add_argument('--plan',required=True,help='digest printed at freeze')
    args = parser.parse_args()
    if args.action=='demo':
        import example300
        example300.smoke()
        print('Synthetic two-return exchange OK; no score.')
    elif args.action=='freeze':
        plan = freeze(args.panel,args.identity,args.worker)
        args.out.mkdir(mode=0o700)
        wire.save(args.out/'plan.json',plan)
        print(pin(plan))
    elif args.action=='run':
        root = args.out.resolve(strict=True)
        plan = read(root/'plan.json')
        expected = freeze(plan['panel'],None if plan['panel']=='selftest' else plan['identity'],args.worker)
        need(pin(plan)==pin(expected)==args.plan,'changed program or plan')
        import host301
        host301.run(root,plan,args.worker)
    else:
        print(wire.encode(score(read(args.ledger),args.plan)).decode())


if __name__=='__main__':
    main()
