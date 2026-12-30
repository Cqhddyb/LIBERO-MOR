"""Use one target and its original container. This measures events, not task success or intent."""
import argparse
import json
from pathlib import Path
import re
import sys
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import vla_diag_rua_receiver_motion as m
from vla_diag_rua_receiver_motion import need,pin

SCHEMA = 'return-monitor-20hz-v1'
ROLES = ('target','container')


def example():
    """An invented six-tick hand-back. No positions from an evaluation run."""
    def body(name,z,contact):
        return dict(name=name,xyz=[[x,0.,z+h] for x,h in
                    ((0.,0.),(0.,0.),(0.,0.),(0.,.04),(.12,.04),(.12,.01),(.12,0.))],fingers=contact)
    return dict(schema=SCHEMA,hz=20,first_step=281,last_step=286,inside_contact='333333',
                target=body('item',.02,'000000'),container=body('box',0.,'333300'))


def verdict(data,touch,atom,start):
    need(set(data)==set(touch)==set(ROLES) and type(atom) is str and re.fullmatch('[0-3]+',atom) and
         all(len(touch[k])==len(atom) for k in ROLES),'unaligned contact and placement streams')
    flags = {name:m.events(data[name],touch[name]) for name in ROLES}
    simultaneous = flags['target'][2] & flags['container'][1] & {i for i,v in enumerate(atom,1) if v=='3'}
    first = min(simultaneous,default=None)
    return dict(first_step=start,last_step=start+len(atom)-1,
                event_steps={name:{k:t+start-1 if t is not None else None for k,t in result[0].items()}
                             for name,result in flags.items()},
                first_co_transport=first+start-1 if first else None,co_transport_samples=len(simultaneous),
                co_transport_without_target_grip=bool(first) and flags['target'][0]['grip'] is None,
                target_transport=bool(flags['target'][1]),container_transport=bool(flags['container'][1]),
                displacement_um={k:{x:v for x,v in data[k].items() if x in ('peak_xy_um','peak_up_um','end_xy_um')}
                                 for k in ROLES})


def evaluate(packet):
    need(type(packet) is dict and set(packet)=={'schema','first_step','last_step','hz','inside_contact',*ROLES}
         and packet['schema']==SCHEMA and type(packet['hz']) is int and packet['hz']==20 and
         all(type(packet[k]) is int and packet[k]>=1 for k in ('first_step','last_step')),'invalid 20 Hz window')
    n = packet['last_step']-packet['first_step']+1
    need(n>=3 and type(packet['inside_contact']) is str and len(packet['inside_contact'])==n,'invalid interval')
    data,touch = {},{}
    for role in ROLES:
        b = packet[role]
        need(type(b) is dict and set(b)=={'name','xyz','fingers'} and type(b['name']) is str and
             b['name'].strip()==b['name'] and len(b['name'])>0 and type(b['xyz']) is list and len(b['xyz'])==n+1
             and all(type(p) is list for p in b['xyz']) and type(b['fingers']) is str and len(b['fingers'])==n,
             'expected body ID, anchor, N post-step xyz samples and N finger masks')
        data[role] = m.reduce_motion(b['xyz'],b['xyz'][-1])
        touch[role] = b['fingers']
    need(packet['target']['name']!=packet['container']['name'],'body reused')
    return dict(schema=SCHEMA,input_digest=pin(packet),**verdict(data,touch,packet['inside_contact'],packet['first_step']))


def replay(transfer=False):
    """Verify every paired receipt and the identical two-body projection available to a new host."""
    import audit294 as audit
    a = audit.a
    if transfer:
        import seal293,seal294
        doc = audit.full(seal294.REST,seal293.REST)
        need(pin(doc)==pin(a.load(HERE/'card.json',seal294.CARD)),'changed transfer card')
        groups = [('pilot',audit.PILOT,a.PILOT),('rest',seal294.REST,seal293.REST)]
    else:
        doc = dict(dev=audit.report('pilot',audit.PILOT,a.PILOT))
        groups = [('pilot',audit.PILOT,a.PILOT)]
    result = {}
    for phase,seal,parent in groups:
        rows = a.checked(phase,parent)
        records = a.load(HERE/(phase+'.json.gz'),seal)
        for row,rec in audit.bind(rows,records,phase):
            t = row['ticket']
            streams = row['physical']['streams']
            orig = rec['origin']
            names = a.card.names(t['scene'])
            bodies = [names[0],names[2 if orig=='tray' else 3]]
            data = dict(zip(ROLES,(rec['motion']['a'],rec['motion'][orig]),strict=True))
            contact = {k:streams['fingers'][body][280:560] for k,body in zip(ROLES,bodies,strict=True)}
            v = verdict(data,contact,streams['atoms'][t['branch'][:2]][280:560],281)
            old = rec['events']
            need(v['co_transport_without_target_grip']==old['joint_no_grip'] and
                 v['co_transport_samples']==old['joint_samples'] and
                 v['first_co_transport']==(old['joint']+280 if old['joint'] else None) and
                 all(v['event_steps'][role][k]==(tick+280 if tick else None)
                     for role,obj in zip(ROLES,('a',orig),strict=True) for k,tick in old['by_body'][obj].items()),
                 'two-body projection drift')
        part = doc['dev' if phase=='pilot' else 'transfer']
        f = part['by_state']['wrong_bin']
        result[phase] = dict(pairs=part['pairs'],replays=len(records),wrong_bin=f['n'],
                             strict=f['strict'],witnessed=f['witnessed'],
                             strict_and_co_transport_without_target_grip=f['strict_and_joint_no_grip'])
    return result


def unique(pairs):
    need(len(dict(pairs))==len(pairs),'duplicate JSON field')
    return dict(pairs)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(required=True,dest='command')
    subs.add_parser('example',help='write synthetic JSON on stdout, not a robot trajectory')
    subs.add_parser('measure',help='process a local JSON record; no policy invocation').add_argument('file',type=Path)
    p = subs.add_parser('verify',help='recount committed controls, no new rollouts')
    p.add_argument('--transfer',action='store_true',help='requires both full ledgers')
    args = cli.parse_args()
    if args.command=='measure':
        data = evaluate(json.loads(args.file.read_bytes(),object_pairs_hook=unique))
    elif args.command=='example':
        data = example()
    else:
        if args.transfer and not (HERE/'seal294.py').exists():
            cli.error('full transfer ledger not present; omit --transfer')
        data = replay(args.transfer)
    print(json.dumps(data,sort_keys=True,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
