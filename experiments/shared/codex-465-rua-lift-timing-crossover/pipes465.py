"""Two independent data-only pipes for the calibration instruments. No launch authority."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
from calibration465 import AT, H, ARMS, HERE, pin, encode, require, services, match, sha
import bridge464 as bridge


def packet(snapshot, tick):
    raw = snapshot.text.encode('utf8')
    return struct.pack('<II',tick,len(raw))+raw+snapshot.front+snapshot.wrist+snapshot.state


def identify(reg,writer,channels):
    # Tick is part of this calibration waveform; it cannot buy a second use of an input.
    return pin([reg[writer],channels])


def bind(reg,writer,worlds,exchange):
    def prepare(snapshot,mode):
        require(mode=='brain' and set(worlds)==set(ARMS),'invalid acquisition')
        tick, = {w.tick for w in worlds.values()}
        return identify(reg,writer,snapshot.digest()),packet(snapshot,tick)
    instrument = bridge.brain_worker(reg[writer],exchange,prepare_model=prepare)
    if writer=='brain':
        return instrument
    def lower(snapshot,mode):
        require(mode=='motor','wrong role')
        return instrument.prepare(snapshot,'brain')
    def decode(blob):
        choice,block,ns = instrument.decode(blob)
        require(choice is False, 'motor cannot delegate')
        return None,block,ns
    return match.Worker(reg[writer],lower,instrument.exchange,decode)


@contextmanager
def channel(writer,labels,tapes,guard):
    """Fixed trusted code only. The two subprocesses do not receive any simulation handles."""
    require(writer in match.ROLES and len(tapes)==len(labels)==4, 'bad materials')
    env = {k:os.environ[k] for k in ('SYSTEMROOT','WINDIR','COMSPEC','PATH','TEMP','TMP','LANG','LOCALAPPDATA')
           if k in os.environ}
    env.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    names,raw = encode(labels),b''.join(tapes)
    expect = sha256(writer.encode()+names+raw).digest()
    with TemporaryDirectory() as tmp,ThreadPoolExecutor(max_workers=1) as pool:
        root = Path(tmp).resolve()
        entry = root/'instrument465.py'
        code = (HERE/entry.name).read_bytes()
        for path,data in ((entry,code),(root/'labels',names),(root/'calibration.bin',raw)):
            with path.open('xb') as dst:
                require(dst.write(data)==len(data),'partial stage')
            require(path.read_bytes()==data,'staging error')
        guard()
        args = [sys.executable,'-B','-I','-S',str(entry),writer,sha(names+raw)]
        with subprocess.Popen(args,cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            def call(payload):
                data = struct.pack('<I',len(payload))+payload
                require(proc.stdin.write(data)==len(data),'short write')
                proc.stdin.flush()
                return proc.stdout.read(42+28*H)
            def exchange(payload,cut):
                t = perf_counter_ns()
                require(t<cut and proc.poll() is None, 'late input or early exit')
                result = pool.submit(call,payload).result(timeout=(cut-t)*1e-9)
                require(perf_counter_ns()<cut,'late reply')
                return result
            try:
                require(pool.submit(proc.stdout.read,32).result(timeout=15)==expect, 'wrong instrument')
                yield proc.pid,exchange
                proc.stdin.close()
                require(proc.wait(12)==0 and not proc.stdout.read(1),'unclean termination')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(12)


@contextmanager
def connected(reg,writer,worlds,labels,tapes,ledger,guard):
    key = services(reg)[writer]
    guard()
    close = ledger.claim(key,key,None,encode(dict(role=writer,group=reg['group'],actor=reg[writer])))
    with channel(writer,labels,tapes,guard) as (pid,exchange):
        yield pid,bind(reg,writer,worlds,exchange)
    close(encode(dict(pid=pid,exit=0)))


def check_calls(reg,role,summary,rec):
    """Verify the complete cross-process schedule including *unchosen* proposals."""
    from calibration465 import variant
    seen = set()
    for row in rec['rounds']:
        at = row['tick']
        for c in row['calls']:
            k = c['mode']
            require(c['key']==identify(reg,k,c['packet']) and c['key'] not in seen and
                    c['choice'] is (at!=AT if k=='brain' else None) and type(c['model_ns']) is int and
                    c['block']==summary['variants'][variant(role,k)]['blocks'][at//H], 'wrong proposal or aperture')
            seen.add(c['key'])
    return seen
