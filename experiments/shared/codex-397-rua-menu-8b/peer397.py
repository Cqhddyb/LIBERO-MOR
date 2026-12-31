"""The same isolated ordered-tools worker, with the exact previously enrolled 8B media."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-393-rua-order-selector'
PRESERVED = HERE.parent/'codex-030-benchmark-execution'/'router8_pin.json'
sys.path.insert(0,str(PREV))
import peer393 as src
from peer393 import sha, enc, pin, need, read, save, wire, grammar, medium

SNAPSHOT = '611e97f3f5c029ccc5f7d99bc6a74f27abfaf90c8875956e186d53defbd0d44e'
PROTOCOL = 'c3c61561936bc956525491324e47c332d695918fd03307d765fdc637fbab3c14'


def unique(entries):
    d = dict(entries)
    need(len(entries)==len(d),'duplicate snapshot field')
    return d


def package():
    need(src.lock()==PROTOCOL,'worker drift')
    snap = json.loads(PRESERVED.read_bytes(),object_pairs_hook=unique)
    need(pin(snap)==medium.MODEL==SNAPSHOT and snap['repo']=='Qwen/Qwen3-VL-8B-Instruct' and
         len(snap['files'])==14,'wrong 8B medium')
    files = src.package()
    files['brain369.py'] = (src.BASE/'brain369.py').read_bytes().replace(b'\r\n',b'\n')
    files['snapshot.json'] = enc(snap)+b'\n'
    need(tuple(files)==(*src.NAMES,'snapshot.json'),'unexpected dependencies')
    return files


def protocol():
    return dict(src.protocol(),snapshot=SNAPSHOT,worker={k:sha(b) for k,b in package().items()},
                parent=PROTOCOL,host=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')))


def lock():
    p = protocol()
    need(enc(p)==enc(read(HERE/'protocol.json')),'changed peer')
    return pin(p)


def qualify(doc):
    p = protocol()
    checks = doc['checks']
    need(type(checks) is list and len(checks)==8 and enc(checks[:4])==enc(checks[4:]) and
         enc(doc)==enc(dict(protocol=p['version'],checks=checks,stack=p['stack'],snapshot=SNAPSHOT,cap=p['cap'],
                            code=[p['worker'][k] for k in src.NAMES])),'peer profile or repeats')
    for r,(q,f,k,v) in zip(checks,grammar.checks()*2,strict=True):
        need(src.generation(r,q,list(map(sha,f)),k)==v,'wrong fixture response')
    need(len({pin(x['generated']) for x in checks})==4,'merged tokens')
    return pin(doc)


def gate():
    lock()
    return qualify(read(HERE/'gate.json'))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--freeze',action='store_true')
    cli.add_argument('--gate',action='store_true')
    args = cli.parse_args()
    if args.freeze:
        save(HERE/'protocol.json',protocol())
    print('protocol',lock())
    if args.gate:
        print('gate',gate())
