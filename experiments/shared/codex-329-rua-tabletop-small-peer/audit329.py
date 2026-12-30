"""Prepare the isolated 2B CPU peer or verify its two ledgers without inference."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import worker329 as small
import vla_diag_rua_tabletop_audit as public
from vla_diag_rua_tabletop_audit import need,pin,t,wire
sys.path.insert(0,str(t.PEER))
import peer320 as transport
from peer320 import worker as codec,sha

ORIGINAL = HERE.parent/'codex-283-rua-visual-tool-binding'
RELAY = '9ead6730c1ae189200375598ac8336e41a97f3e1756c156e01b39de93a2a2381'


def files():
    raw = {k:(p/k).read_bytes().replace(b'\r\n',b'\n') for k,p in
           [('worker329.py',HERE),('infer283.py',ORIGINAL),('snapshot.json',ORIGINAL)]}
    need(pin(json.loads(raw['snapshot.json']))==small.SNAPSHOT,'different 2B snapshot')
    # Reuse only the frozen wire parser, receipt checker and binary decision helpers. No 8B call or gate.
    raw['codec320.py'] = transport.files()['worker320.py']
    return raw


def profile():
    return small.profile(files())


def gate(doc,anchor=None):
    spec = profile()
    need(pin(doc)==pin(small.qualify(codec,spec,doc['checks'])) and
         (anchor is None or doc['anchor']==anchor),'different participant, probe or anchor')
    return doc['anchor']


def enrollment(anchor):
    need(t.h.valid(anchor) and sha((t.HERE/'relay322.py').read_bytes().replace(b'\r\n',b'\n'))==RELAY,
         'bad anchor or relay')
    return t.make_plan(pin(dict(profile=profile(),communication=anchor)),RELAY)


def align(rows,calls):
    """Match each worker record to the ordered host after independent 322 validation."""
    seen = {}
    i = wait = service = 0
    need(type(calls) is list and 32<=len(calls)<=48,'incomplete worker ledger')
    for r in rows:
        user = t.bridge.host.validate(r['registration'])
        for d,event in zip(r['receipt']['decisions'],r['events'],strict=True):
            question = t.bridge.host.prompt(user,d['field'])
            _,parts = t.bridge.describe(question,'composed','direct')
            for (name,prompt),req in zip(parts,event['calls'],strict=True):
                need(i<len(calls),'missing worker call')
                c = calls[i]
                codec.check(c)
                need(name==req['name'] and c['prompt']==sha(prompt.encode()) and
                     all(c[k]==req[k] for k in ('question','packet','answer')) and c['local_ns']<=req['wait_ns'],
                     'different question, packet, answer or impossible service time')
                code = pin(dict(c,local_ns=0))
                need(seen.setdefault(c['question'],code)==code,'inconsistent repeated inference')
                wait += req['wait_ns']
                service += c['local_ns']
                i += 1
    need(i==len(calls),'extra worker call')
    return dict(count=i,distinct=len(seen),repeat=i-len(seen),exchange_ns=wait,service_within_exchange_ns=service,
                pure_compute_ns=None)


def offsets(times,host):
    stages = (['start','ready','host','prefixes']+['delivery_'+str(k) for k in range(16)]+['peer_exit']+
              ['replay_'+str(k) for k in range(16)]+['sealed','end'])
    need(set(stages)==set(times) and times['start']==0 and all(type(v) is int for v in times.values()) and
         all(times[a]<times[b] for a,b in zip(stages,stages[1:])),'bad timing boundaries')
    markers = ('start','ready','host','prefixes','delivery_15','peer_exit','replay_15','end')
    labels = ('load_and_gate','relay_setup','host_and_prefixes','online_including_setup','peer_exit',
              'independent_replay','seal_and_close')
    group = {k:times[b]-times[a] for k,a,b in zip(labels,markers[:-1],markers[1:],strict=True)}
    need(sum(group.values())==times['end'] and host['timing']['total_including_reset_judge']['total']<=
         group['online_including_setup'],'inconsistent host time')
    return group


def report(ledger,worker,receipt,seal,anchor):
    plan = enrollment(anchor)
    need(pin(receipt)==seal and set(receipt)=={'gate','worker','ledger','plan','calls','offset_ns'} and
         set(worker)=={'gate','calls'} and receipt['worker']==pin(worker) and receipt['gate']==pin(worker['gate'])
         and receipt['plan']==pin(plan)==pin(ledger['plan']),'wrong registration, participant or seal')
    gate(worker['gate'],anchor)
    result = public.participant(ledger,receipt['plan'],receipt['ledger'])
    host = result['host']
    stats = align(ledger['records'],worker['calls'])
    need(stats['count']==receipt['calls']==host['adapter']['peer_calls'] and
         stats['distinct']==host['distinct_inner'] and stats['repeat']==host['repeated_inner'] and
         stats['exchange_ns']==host['adapter']['peer_exchange_within_wait_ns']<=host['adapter']['host_wait_ns'],
         'unreconciled host and worker')
    return dict(schema='rua-tabletop-2b-joined-v1',seal=seal,anchor=anchor,worker=receipt['worker'],
                public_report=pin(result),calls=stats,intervals_ns=offsets(receipt['offset_ns'],host),
                participant=result)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='mode',required=True)
    prepare = modes.add_parser('prepare')
    prepare.add_argument('folder',type=Path)
    check = modes.add_parser('gate')
    check.add_argument('record',type=Path)
    verify = modes.add_parser('verify')
    verify.add_argument('folder',type=Path)
    verify.add_argument('--seal',required=True)
    verify.add_argument('--anchor',required=True)
    args = cli.parse_args()
    if args.mode=='prepare':
        args.folder.mkdir(mode=0o700)
        for k,raw in files().items():
            with (args.folder/k).open('xb') as dest:
                dest.write(raw)
        print(pin(profile()))
    elif args.mode=='gate':
        anchor = gate(t.archive(args.record))
        print(anchor,pin(enrollment(anchor)))
    else:
        def read(name):
            return t.archive(args.folder/name)
        result = report(read('ledger.json.gz'),read('worker.json.gz'),read('receipt.json.gz'),args.seal,args.anchor)
        public.verify(result,args.folder/'card.json')
        print(*public.describe_participant(result['participant']),sep='\n')
        print('Matched worker evidence (not pure compute):',result['calls'])
        print('Report SHA-256:',pin(result))


if __name__=='__main__':
    main()
