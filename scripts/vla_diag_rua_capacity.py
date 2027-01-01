"""Read-only veto for four matched OSC worlds, no local model. No grants or retries.

Use inside the trusted coordinator *before* its first permanent reservation. The
capacity record is not a reusable permit, a performance sample or a task score.
"""
import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import time

GIB = 1 << 30
SECOND = 1_000_000_000
PROFILE = 'local-four-glfw-sequential-replay-v1'


def require(cond, why):
    if not cond:
        raise ValueError(why)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def pin(obj):
    return sha256(encode(obj)).hexdigest()


def limits(stage, opened):
    require(type(opened) is int, 'invalid world count')
    if stage=='start' and opened==0:
        # 8 GiB floor + 1.5 GiB startup + 4 x 1 GiB worlds + 0.5 GiB headroom.
        return 3, 14*GIB
    if stage=='open' and 0<=opened<4:
        return 1, (8+4-opened)*GIB+GIB//2
    if stage=='control' and opened==4:
        return 1, 8*GIB+GIB//2
    if stage=='replay' and opened==0:
        # One new isolated no-render worker; do not overlap live worlds and replay.
        return 1, 10*GIB
    raise ValueError('invalid stage or concurrent replay')


def evaluate(stage, opened, samples, now_ns):
    count, ram = limits(stage, opened)
    require(type(now_ns) is int and now_ns>=0 and type(samples) is list, 'invalid clock or samples')
    reasons = set()
    previous = None
    if len(samples)!=count:
        reasons.add('sample_count')
    for row in samples:
        require(type(row) is dict and set(row)=={'at_ns','memory_bytes','disk_bytes','stop'},'bad sample')
        at = row['at_ns']
        require(type(at) is int and at>=0,'bad timestamp')
        if at>now_ns or (previous is not None and not 3*SECOND<=at-previous<=6*SECOND):
            reasons.add('sample_time')
        previous = at
        for field,limit in [('memory_bytes',ram),('disk_bytes',20*GIB)]:
            x = row[field]
            if type(x) is not int or x<0:
                reasons.add(field+'_unavailable')
            elif x<=limit:
                reasons.add(field+'_low')
        if row['stop'] is True:
            reasons.add('stop')
        elif row['stop'] is not False:
            reasons.add('stop_unavailable')
    if previous is not None and now_ns-previous>=SECOND:
        reasons.add('stale')
    return dict(profile=PROFILE,stage=stage,opened=opened,at_ns=now_ns,samples=samples,
                memory_exclusive_lower_bound=ram,disk_exclusive_lower_bound=20*GIB,
                veto=bool(reasons),reasons=sorted(reasons),issued=False,score=None)


def verify(doc, expected):
    require(pin(doc)==expected,'wrong external commitment')
    want = evaluate(doc['stage'],doc['opened'],doc['samples'],doc['at_ns'])
    require(encode(want)==encode(doc),'inconsistent decision')
    return want


def available():
    if sys.platform!='win32':
        raise OSError('this profile requires Windows physical memory counters')
    buf = (ctypes.c_uint64*8)()
    buf[0] = ctypes.sizeof(buf)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(buf)):
        raise ctypes.WinError()
    return int(buf[2])


def sample(root, stops, epoch):
    def safe(fn):
        try:
            return fn()
        except (OSError,ValueError,RuntimeError):
            return None
    def halted():
        # Permission errors must not masquerade as missing STOP files.
        for f in stops:
            try:
                f.lstat()
                return True
            except FileNotFoundError:
                pass
        return False
    def disk():
        require(root.is_absolute() and root.is_dir() and root.resolve(strict=True)==root, 'invalid private root')
        return shutil.disk_usage(root).free
    return dict(at_ns=time.monotonic_ns()-epoch,memory_bytes=safe(available),disk_bytes=safe(disk),stop=safe(halted))


class Refused(RuntimeError):
    def __init__(self, receipt):
        self.receipt = receipt
        super().__init__(','.join(receipt['reasons']))


class Guard:
    """Trusted-side only. A failed attempt permanently closes this guard.

    Existing STOP, resource, identity and on-write guards remain mandatory. Send
    every receipt to a trusted append-only sink before returning to the issuer.
    """
    def __init__(self, root, sink, *, extra_stops=(), probe=sample, clock=time.monotonic_ns, sleep=time.sleep):
        self.root = root
        self.stops = (root/'STOP',*extra_stops)
        require(all(p.is_absolute() for p in self.stops),'absolute STOP paths required')
        self.sink,self.probe,self.clock,self.sleep = sink,probe,clock,sleep
        self.epoch = clock()
        self.next = ('start',0)

    def check(self,stage,opened):
        expected,self.next = self.next,None
        require(expected==(stage,opened) and expected is not None,'out of order or closed')
        n,_ = limits(stage,opened)
        samples = []
        for i in range(n):
            if i:
                self.sleep(3.05)
            row = self.probe(self.root,self.stops,self.epoch)
            samples.append(row)
            if row['stop'] is not False:
                break
        doc = evaluate(stage,opened,samples,self.clock()-self.epoch)
        self.sink(encode(doc))
        if doc['veto']:
            raise Refused(doc)
        require(0<=self.clock()-self.epoch-samples[-1]['at_ns']<SECOND,'sink delay; no authorization')
        if stage=='start':
            self.next = ('open',0)
        elif stage=='open':
            self.next = ('open',opened+1) if opened<3 else ('control',4)
        elif stage=='control':
            self.next = ('replay',0)
            self.remaining = 4
        else:
            self.remaining -= 1
            if self.remaining:
                self.next = ('replay',0)
        return doc


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest='op',required=True)
    live = cmd.add_parser('check')
    live.add_argument('root',type=Path)
    live.add_argument('--stop',type=Path,action='append',default=[])
    live.add_argument('--out',type=Path)
    old = cmd.add_parser('verify')
    old.add_argument('file',type=Path)
    old.add_argument('expected')
    args = cli.parse_args()
    if args.op=='verify':
        raw = args.file.read_bytes()
        doc = json.loads(raw)
        require(raw in (encode(doc)+b'\n',encode(doc)+b'\r\n'),'expected canonical receipt')
        print(json.dumps(verify(doc,args.expected),indent=2))
        return 0
    def save(raw):
        if args.out is not None:
            with args.out.open('xb') as out:
                out.write(raw+b'\n')
                out.flush()
                os.fsync(out.fileno())
        print(raw.decode('ascii'))
        print(sha256(raw).hexdigest())
    guard = Guard(args.root,save,extra_stops=args.stop)
    try:
        guard.check('start',0)
    except Refused:
        return 2
    return 0


if __name__=='__main__':
    sys.exit(main())
