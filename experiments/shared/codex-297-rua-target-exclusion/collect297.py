"""Verify issued tickets and private replay before compressing non-coordinate event streams."""
from pathlib import Path
import argparse
import gzip
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import capture297 as c
from capture297 import p, read, pin, sha, need, np
import read297 as audit


def one(root,ticket,receipt):
    folder = root/pin(ticket)
    need(read(folder/'issued.json')==ticket and read(folder/'complete.json')==receipt,'ticket drift')
    need(read(folder/'primary'/'returns.json')==receipt['returns'],'missing returns')
    tape = np.load(folder/'actions.npy',allow_pickle=False)
    need(tape.dtype==np.dtype('<f4') and tape.shape==(280,7) and sha(tape.tobytes())==receipt['physical']['actions'],
         'action mismatch')
    for phase in ('primary','repeat'):
        d = folder/phase
        need(read(d/'physical.json')==receipt['physical'] and pin(read(d/'view.json'))==ticket['view'] and
             read(d/'wall.json')['command_block_ns']>0,'physical drift')


def collect(root,phase,seal):
    root = root/'branches'
    rows = []
    for name in (('pilot','train_rest') if phase=='train' else ('partial_pilot','partial_rest')):
        block = read(root/name/'complete.json')
        tickets = audit.order(name,seal)
        need(read(root/name/'order.json')==tickets,'order drift')
        print(name,audit.verify(name,block,seal))
        for t,r in zip(tickets,block,strict=True):
            one(root,t,r)
        rows.extend(block)
    print(phase,audit.verify(phase,rows,seal))
    if phase=='train':
        print(audit.gate(rows))
    data = p.encode(rows)+b'\n'
    dest = p.HERE/(phase+'-events.json.gz')
    if not dest.exists():
        with dest.open('xb') as f:
            f.write(gzip.compress(data,mtime=0))
    need(gzip.decompress(dest.read_bytes())==data,'archive mismatch')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('phase',choices=('train','partial'))
    ap.add_argument('--seal',required=True)
    args = ap.parse_args()
    collect(args.root.resolve(),args.phase,args.seal)
