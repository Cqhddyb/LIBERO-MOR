"""New policy: forced output syntax, unforced semantic choice, independent admission."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-384-rua-paired-2b')]
import peer384 as parent
from peer384 import sdk, base, old, wire, sha, enc, need, pin, read, save
import grammar385 as grammar

NAMES = ('brain385.py','grammar385.py','wire379.py','brain369.py','policy369.py')


def package():
    files = parent.package()
    del files['brain379.py']
    for n in NAMES[:2]:
        files[n] = (HERE/n).read_bytes().replace(b'\r\n',b'\n')
    return files


def protocol():
    spec = parent.protocol()
    spec.update(version='paired-schema-2b-v1',format='two-string-token-trie',
                worker={k:sha(v) for k,v in package().items()})
    spec['host'][Path(__file__).relative_to(ROOT).as_posix()] = sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))
    return spec


def lock():
    p = protocol()
    need(enc(p)==enc(read(HERE/'protocol.json')) and pin(p)!=parent.lock(),'wrong policy')
    return pin(p)


def examine(doc):
    checks = doc['checks']
    p = protocol()
    need(len(checks)==8 and enc(doc)==enc(dict(protocol='schema-constrained-v1',checks=checks,
         stack=base.STACK,snapshot=parent.SNAPSHOT,cap=wire.CAP,code=[p['worker'][n] for n in NAMES])),
         'mismatched device or code')
    details = []
    for r,(text,frames,field,want) in zip(checks,grammar.checks()*2,strict=True):
        v = base.generation(r,text,[sha(f) for f in frames],field)
        details.append(dict(field=field,parsed=v is not None,correct=v==want))
    return dict(items=details,repeated=enc(checks[:4])==enc(checks[4:]))


def qualify(doc):
    results = examine(doc)
    need(results['repeated'] and all(r['parsed'] and r['correct'] for r in results['items']),
         'format, semantic control or determinism failure')
    return pin(doc)


def registration():
    gate = qualify(read(HERE/'gate.json'))
    plan = sdk.register(pin(dict(protocol=lock(),admission=gate)))
    need(not set(plan['keys']).intersection(x['key'] for x in sdk.roster()),'key collision')
    return plan


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_mutually_exclusive_group()
    for option in ('freeze','gate','register','verify'):
        cmd.add_argument('--'+option,action='store_true')
    args = cli.parse_args()
    if args.freeze:
        save(HERE/'protocol.json',protocol())
    print('protocol',lock())
    if args.gate or args.register or args.verify:
        print('admission',qualify(read(HERE/'gate.json')))
    if args.register or args.verify:
        p = registration()
        if args.register:
            save(HERE/'plan.json',p)
        need(enc(p)==enc(read(HERE/'plan.json')),'policy registration drift')
        print('policy',p['policy'],'registration',pin(p))
