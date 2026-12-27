"""One incident only: verify 0–33, quarantine 34 and permit only untouched 35–47.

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


def verify_locks(root):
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
    need(not (root/'suffix').exists() and all(not (root/r.trial(i)[-1]).exists() for i in NEW),
         'suffix already assigned or attempted')
    return result


def dispatch(root,args):
    record = verify_locks(root)
    if args.inspect:
        print('preflight',sha(encode(record)),flush=True)
        return
    need(args.gpu is not None and args.worker_python and args.dependencies,'missing policy configuration')
    phase = root/'suffix'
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
        for i in NEW:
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
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies',type=Path)
    args = ap.parse_args()
    dispatch(args.root.resolve(strict=True),args)
