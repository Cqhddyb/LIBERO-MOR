"""Independent small-vision-model peer: pin bytes and check admission without loading a model."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE),str(ROOT/'scripts')]
import vla_diag_rua_intent_host as sdk
from vla_diag_rua_intent_host import old, pin, read, save, sha, need, enc, wire
import enroll379 as base

SNAPSHOT = '9106e0b6e0c9fe5a02ecc0fd0fc644b61649f77e672cdfe50426aef19b9c652d'
SMALL = HERE.parent/'codex-283-rua-visual-tool-binding'/'snapshot.json'
NAMES = ('brain379.py','wire379.py','brain369.py','policy369.py')


def package():
    snapshot = read(SMALL)
    need(pin(snapshot)==SNAPSHOT and snapshot['repo']=='Qwen/Qwen3-VL-2B-Instruct' and
         len(snapshot['files'])==10 and sum(row[0] for row in snapshot['files'].values())==4266640306,
         'small checkpoint mismatch')
    files = {name:((base.BASE if '369' in name else old.HERE)/name).read_bytes().replace(b'\r\n',b'\n')
             for name in NAMES}
    need([sha(v) for v in files.values()]==old.code() and old.enroll(read(old.HERE/'gate.json'))==old.GATE,
         'original source drift')
    src = files['brain369.py']
    need(src.count(base.MODEL.encode())==1 and SNAPSHOT!=base.MODEL,'ambiguous media binding')
    files['brain369.py'] = src.replace(base.MODEL.encode(),SNAPSHOT.encode()).replace(b'exact 8B snapshot',b'exact 2B snapshot')
    files['snapshot.json'] = enc(snapshot)+b'\n'
    return files


def protocol():
    files = package()
    sources = (Path(__file__),Path(sdk.__file__),Path(old.__file__),Path(base.__file__))
    return dict(version='paired-2b-v1',panel=sdk.SOURCE,snapshot=SNAPSHOT,stack=base.STACK,device='cpu',
                dtype='bfloat16',attention='sdpa',threads=8,beams=1,sample=False,cap=wire.CAP,
                format='tool-json',timeout_ns=old.LIMIT,requests=192,retries=0,
                worker={n:sha(data) for n,data in files.items()},
                host={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in sources})


def lock():
    p = protocol()
    need(enc(p)==enc(read(HERE/'protocol.json')),'policy changed')
    return pin(p)


def qualify(doc):
    checks = doc['checks']
    spec = protocol()
    evidence = dict(protocol='two-turn-generative-v1',checks=checks,stack=base.STACK,snapshot=SNAPSHOT,
                    cap=wire.CAP,code=[spec['worker'][n] for n in NAMES])
    need(enc(doc)==enc(evidence) and len(checks)==4 and enc(checks[:2])==enc(checks[2:]),
         'wrong checkpoint, code, protocol or inconsistent black controls')
    for r,(text,frames,field,want) in zip(checks,wire.smoke()*2,strict=True):
        need(base.generation(r,text,[sha(f) for f in frames],field)==want,'black image check failed')
    return pin(doc)


def registration():
    peer = pin(dict(protocol=lock(),admission=qualify(read(HERE/'gate.json'))))
    plan = sdk.register(peer)
    need(len(set(plan['keys']))==192,'overlapping requests')
    return plan


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_mutually_exclusive_group()
    cmd.add_argument('--freeze',action='store_true')
    cmd.add_argument('--gate',action='store_true')
    cmd.add_argument('--register',action='store_true')
    cmd.add_argument('--verify',action='store_true')
    args = cli.parse_args()
    if args.freeze:
        save(HERE/'protocol.json',protocol())
    print('protocol',lock())
    if args.gate or args.register or args.verify:
        print('admission',qualify(read(HERE/'gate.json')))
    if args.register or args.verify:
        plan = registration()
        if args.register:
            save(HERE/'plan.json',plan)
        need(enc(plan)==enc(read(HERE/'plan.json')),'enrollment drift')
        print('policy',plan['policy'],'registration',pin(plan))
