"""Source audit and read-only checks for a single clocked engineering quartet. No actuation."""
import argparse
import gzip
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import vla_diag_rua_contact_clock as gate
import vla_diag_rua_contact_clock_runtime as runtime
from vla_diag_rua_contact_clock import contact, digest, canonical, read, save, source, need, sha

TRAIN, TEST = '410-04','410-08'
H = 10
SIZE = 28*H
SETTLE = struct.pack('<7f',0,0,0,0,0,0,1)


def split(cat):
    a,b = contact.pairs.select(cat,[TRAIN,TEST])
    need(a['room']=='kitchen' and b['room']=='living' and a['meanings']==b['meanings'] and
         a['seed']==410004 and b['seed']==410008 and a['screen']['start']['reset']!=b['screen']['start']['reset']
         and not set(a['requests']) & set(b['requests']), 'wrong separation')
    row, = [r for r in contact.ref.verify('tail')['records'] if r['index']==4]
    demos = [row['arms'][z] for z in (1,3)]
    return b,demos


def policy(raw,role):
    k = role//2
    prefix = (12,23)[role%2]
    track = raw[k*230*28:(k+1)*230*28]
    tape = track[:prefix*SIZE]+track[120*28:145*28]+SETTLE*(280-prefix*10-25)
    need(len(tape)==280*28 and len(track)==230*28,'bad motion slices')
    return [tape[i:i+SIZE] for i in range(0,len(tape),SIZE)]


def prepare(cat,folder,train):
    _,demos = split(cat)
    need(not folder.exists() and not folder.is_relative_to(ROOT) and not train.is_relative_to(ROOT), 'wrong location')
    material = bytearray()
    for z,r in zip((1,3),demos,strict=True):
        key = r['key']
        unit = train/key
        commands = (unit/'applied.bin').read_bytes()
        need(read(unit/'issued.spent')==read(unit/'replay.spent')==key and read(unit/'confirmed.json')==r and
             len(commands)==280*28 and sha(commands)==r['motion']['commands'] and
             sha((unit/'task.bddl').read_bytes())==contact.task.generate(4,z)[0]['bddl'] and
             r['replayed']==digest(r['motion']), 'development original mismatch')
        material.extend(commands[:230*28])
    folder.mkdir()
    runtime.write(folder/'motor.bin',material)
    for name in ('upper.py','skill.py'):
        runtime.write(folder/name,(HERE/name).read_bytes())
    plan = gate.register(cat,TEST,source(folder/'upper.py'),source(folder/'skill.py'),sha(material),H,True)
    save(HERE/'plan.json',plan)
    definitions = dict(train=TRAIN,test=TEST,sources=[dict(key=r['key'],replayed=r['replayed'],
                       tape=r['motion']['commands']) for r in demos],asset=sha(material),
                       blocks=[[sha(b) for b in policy(material,k)] for k in range(4)])
    save(HERE/'motions.json',definitions)
    ticket = dict(plan=digest(plan),definition=digest(definitions),reader=source(Path(__file__)),
                  keys=[j['key'] for j in plan['native']['jobs']])
    save(HERE/'release.json',ticket)
    print('plan',digest(plan),'release',digest(ticket))


def locked(cat):
    ticket,plan,defs = (read(HERE/(name+'.json')) for name in ('release','plan','motions'))
    test,demos = split(cat)
    native = plan['native']
    actor = native['actor']
    need(gate.locked(cat,plan,ticket['plan'])==test and ticket['reader']==source(Path(__file__)) and
         actor==dict(chunk=10,skill=source(HERE/'skill.py'),upper=source(HERE/'upper.py'),config=defs['asset']) and
         plan['check_asset'] and digest(defs)==ticket['definition'] and defs['train']==TRAIN and defs['test']==TEST and
         defs['sources']==[dict(key=r['key'],replayed=r['replayed'],tape=r['motion']['commands']) for r in demos] and
         len(defs['blocks'])==4 and all(len(b)==28 for b in defs['blocks']) and
         ticket['keys']==[j['key'] for j in native['jobs']] and len(set(ticket['keys']))==4 and
         not set(ticket['keys']) & {k for i in range(16) for k in contact.ref.group(i)['keys']}, 'identity mismatch')
    return plan,defs,ticket


def control(row,trace,expected):
    target = [12,23][row['role']%2]
    direct,skill = 0,0
    for i,b in enumerate(trace['rows']):
        if b['writer'] not in ('unasked','expired'):
            need(b['writer']==('skill' if i<target else 'direct') and b['selected']==expected[i],
                 'wrong planned hand-back or motion')
        if b['writer']=='skill':
            skill += b['count']
        else:
            direct += b['count']
    need((skill,direct)==(row['clock']['skill'],row['clock']['direct']), 'wrong controller budget')
    return dict(planned_skill_ticks=target*10, full_prefix=skill==target*10, lift_ticks=min(25,direct),
                complete_lift=direct>=25)


def report(cat,plan,defs,doc,seal):
    result = gate.verify(cat,plan,digest(plan),doc,seal)
    for row,u,blocks in zip(result['rows'],doc['units'],defs['blocks'],strict=True):
        row['delivery'] = control(row,u['trace'],blocks)
    return result


def publish(cat,plan,defs,store,folder):
    root = store/('batch-'+digest(plan))
    need(read(root/'plan.json')==plan,'wrong private plan')
    doc = read(root/'evidence.json')
    seal = digest(doc)
    need(read(root/'result.json')==gate.verify(cat,plan,digest(plan),doc,seal),'changed batch')
    start,_ = split(cat)
    actor = plan['native']['actor']
    material = (folder/'motor.bin').read_bytes()
    for j,u in zip(plan['native']['jobs'], doc['units'],strict=True):
        where = store/j['key']
        record = read(where/'measured.json')
        need(record=={k:v for k,v in u.items() if k not in ('replayed','replay_ns')} and
             read(where/'verified.json')==u and read(where/'replay.spent')==dict(motion=u['replayed'],
             commands=u['motion']['commands']), 'missing or altered original')
        runtime.private(where,start,j,actor,record)
        expected = policy(material,j['role'])
        for i,b in enumerate(u['trace']['rows']):
            if b['writer'] in ('direct','skill'):
                need((where/f'proposal-{i}.bin').read_bytes()==expected[i], 'wrong actual proposal')
    card = report(cat,plan,defs,doc,seal)
    runtime.write(HERE/'evidence.json.gz',gzip.compress((canonical(doc)+'\n').encode('ascii'),mtime=0))
    save(HERE/'card.json',card)
    print('published',seal,digest(card))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    opt = cli.add_mutually_exclusive_group(required=True)
    opt.add_argument('--prepare',type=Path,metavar='DEMO_DIRECTORY')
    opt.add_argument('--preflight',action='store_true')
    opt.add_argument('--publish',action='store_true')
    opt.add_argument('--verify',action='store_true')
    cli.add_argument('--folder',type=Path)
    cli.add_argument('--store',type=Path)
    cli.add_argument('--release')
    a = cli.parse_args()
    cat = contact.catalog()
    if a.prepare:
        prepare(cat,a.folder.resolve(),a.prepare.resolve(strict=True))
    plan,defs,ticket = locked(cat)
    if a.verify:
        card = read(HERE/'card.json')
        need(report(cat,plan,defs,contact.ref.read(HERE/'evidence.json.gz'),card['seal'])==card,'result mismatch')
        print('report',digest(card),'requests',len(card['rows']))
    else:
        folder = a.folder.resolve(strict=True)
        files = tuple(folder/f for f in ('upper.py','skill.py','motor.bin'))
        material = files[-1].read_bytes()
        runtime.files_ok(plan,*files)
        need(not folder.is_relative_to(ROOT) and {f.name for f in folder.iterdir()}=={f.name for f in files} and
             len(material)==2*230*28 and defs['blocks']==[[sha(b) for b in policy(material,r)] for r in range(4)],
             'unexpected actor files or wrong templates')
        if not a.prepare:
            need(digest(ticket)==a.release, 'wrong authorization')
        if a.publish:
            publish(cat,plan,defs,a.store.resolve(strict=True),folder)
        else:
            runtime.preflight(a.store.resolve(strict=True),plan,digest(plan),files)
            print('fresh',len(ticket['keys']),digest(ticket))
