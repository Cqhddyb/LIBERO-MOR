"""Incident-specific dispatch: verify 0–33 and check the exact stop before any untouched slot.

This is not a retry command. For new runs start with run145.py instead.
"""
import argparse
from pathlib import Path

import run145 as r
from run145 import encode,need,read,save,sha

PREFIX = 'e2ebb54f9701f955475d9ae1c8e368ca181ec0026e97a4c905cfbc7f901c658c'
SOURCE = 'b3db94113ae69224febedbd70343f9f35636c0e72a3f22d14cbe4a428957b159'
STDOUT = '9ca3492bd192721c08e5b48c1e140f34dc5dc7125424b35bdccdabc7c45cb37b'
STDERR = '8300afb11d8253023f4e24a2701e46d42d4e720c4fcb82b4fe5867503b314e25'
FAILED = '2d81649d7dee7eb876d746831554b63ad7d17ed12765025a00a55645c07c8f5d'
NEW = tuple(range(35,48))
SECOND = '644660dd5c96e1c8fb575f8d596c07fafc08fa1d286637a8a1b34e3d680f5823'
SECOND_LOGS = ['7f42d97e7d5cd552591b2b203e5bcb3264a50a565ce0cef455032cc18e5d827f',
               'f76d4d4c40493b511759db0db0a725a7ac1d3d552f07a91fdd82b2aa04f4f7bc']


def incident(rows):
    need(len(rows)==34 and sha(encode(rows))==PREFIX and r.trial(34)[-1]==FAILED,'unregistered interruption')
    for i,row in enumerate(rows):
        need(r.verify(i,row)['exclusive'],'missing boundary isolation')
    for k in range(8):
        r.quartet(k,rows[4*k:4*k+4])
    need(sha(Path(r.__file__).read_bytes().replace(b'\r\n',b'\n'))==SOURCE,'original execution changed')
    return dict(source=SOURCE,prefix=PREFIX,logs=[STDOUT,STDERR],slot=34,key=FAILED,
                fault='physics_warning_QACC',dof=0,simulator_display_s=5.994,
                episode_tick=None,model_outcome=None,replay=None,resubmit=False,untouched=list(NEW))


def second_incident(first):
    jobs = r.geom.locked()['jobs']
    need(sha(encode(first))=='f1a778d76ef3540f648d86ad90e0de902354db370b0f56de7af53f0dd5d216c5' and
         r.trial(35)[-1]==SECOND,'wrong original incident')
    starts = []
    for k in range(8,12):
        common = {jobs[j]['physical_sha256'] for j in range(k*4,k*4+4)}
        need(len(common)==1,'not a common start')
        starts.append(common.pop())
    need(len(set(starts))==4,'unexpected physical overlap')
    return dict(previous=sha(encode(first)),logs=SECOND_LOGS,slot=35,key=SECOND,starts=starts,
                fault='physics_warning_QACC',dof=0,simulator_display_s=5.732,
                episode_tick=None,model_outcome=None,replay=None,resubmit=False,untouched=list(range(36,48)))


def verify_locks(root,after_second=False):
    # Fail closed before starting any worker or creating a new assignment.
    out,err = [(root.parent/f'rest0.{ext}').read_bytes() for ext in ('out','err')]
    need((root.parent/'rest0.exit').read_text().strip()=='1' and sha(out)==STDOUT and sha(err)==STDERR and
         b'huge value in QACC at DOF 0' in out and b'ValueError: physics warning' in err,'unknown stop')
    need(sha(encode(read(root/'rest-0/synthetic.json')))==r.PROFILE and
         read(root/'rest-0/groups.json')==list(range(1,12)),'unknown original dispatch')
    frozen = root/FAILED
    need({x.name for x in frozen.iterdir()}=={'attempt.json','task.bddl'} and
         read(frozen/'attempt.json')==dict(slot=34,gate=r.GATE,profile=r.PROFILE) and
         sha((frozen/'task.bddl').read_bytes())==r.geom.locked()['jobs'][34]['bddl_sha256'],'changed failed slot')
    rows = [read(root/r.trial(i)[-1]/'receipt.json') for i in range(34)]
    result = incident(rows)
    need({x.name for x in root.glob('group-*.json')}=={f'group-{k}.json' for k in range(8)} and
         all(read(root/f'group-{k}.json')==rows[4*k:4*k+4] for k in range(8)),'quartet discrepancy')
    if after_second:
        need(read(root/'suffix/incident.json')==result and
             sha(encode(read(root/'suffix/synthetic.json')))==r.PROFILE,'unregistered previous dispatch')
        result = second_incident(result)
        logs = [(root.parent/f'suffix.{ext}').read_bytes() for ext in ('out','err')]
        need((root.parent/'suffix.exit').read_text().strip()=='1' and list(map(sha,logs))==SECOND_LOGS and
             b'huge value in QACC at DOF 0' in logs[0] and b'ValueError: physics warning' in logs[1],
             'unknown second stop')
        frozen = root/SECOND
        need({x.name for x in frozen.iterdir()}=={'attempt.json','task.bddl'} and
             read(frozen/'attempt.json')==dict(slot=35,gate=r.GATE,profile=r.PROFILE) and
             sha((frozen/'task.bddl').read_bytes())==r.geom.locked()['jobs'][35]['bddl_sha256'],'changed second slot')
    name = 'last' if after_second else 'suffix'
    need(not (root/name).exists() and all(not (root/r.trial(i)[-1]).exists() for i in result['untouched']),
         'suffix already assigned or attempted')
    return result


def dispatch(root,args):
    record = verify_locks(root,args.last_groups)
    if args.inspect:
        print('preflight',sha(encode(record)),flush=True)
        return
    need(args.gpu is not None and args.worker_python and args.dependencies,'missing policy configuration')
    phase = root/('last' if args.last_groups else 'suffix')
    phase.mkdir()
    save(phase/'incident.json',record)
    need(r.g.configure(phase)==r.g.prior()['stack'] and r.g.assets()==26,'stack drift')
    adapter = r.base.gate.NATIVE.entry
    with r.g.cam.exclusive_device(args.gpu) as egl,r.policy_worker(adapter,args.worker_python,args.dependencies) as client:
        r.base.gate.handshake(client.info,adapter.read_bytes(),r.base.gate.NATIVE)
        client.smoke_check()
        need(r.exclusive(client,args.gpu),'device busy')
        profile = r.policy_profile(client)
        save(phase/'synthetic.json',profile)
        need(sha(encode(profile))==r.PROFILE,'synthetic response mismatch')
        print('profile',r.PROFILE,flush=True)
        rows = []
        for i in record['untouched']:
            need(not (root/r.trial(i)[-1]).exists() and r.exclusive(client,args.gpu),'occupied key or GPU')
            result = r.execute(root,i,client,egl,args.gpu)
            need(result['exclusive'],'shared device; do not resubmit')
            rows.append(result)
            if i>=39 and i%4==3:
                pin = r.quartet(i//4,rows[-4:])
                save(root/f'group-{i//4}.json',rows[-4:])
                print('quartet',i//4,pin,flush=True)
        save(phase/'verified.json',rows)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--inspect',action='store_true')
    ap.add_argument('--last-groups',action='store_true',help='only for the verified second stop, slots 36–47')
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies',type=Path)
    args = ap.parse_args()
    dispatch(args.root.resolve(strict=True),args)
