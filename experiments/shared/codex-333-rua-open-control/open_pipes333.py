"""Trusted host adapter for two owned local processes; not a sandbox or remote launcher."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Event, Timer
from time import get_clock_info, perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts')]
import open_worker333 as wire
from open_worker333 import require
import vla_diag_rua_open_control as oc


def request(packet, nonce):
    text = packet.text.encode('utf8')
    require(len(nonce) == 16 and 0 < len(text) <= wire.MAX_TEXT and packet.text.strip() and
            all(type(x) is bytes and len(x) == size for x, size in zip(packet[1:],
                (wire.IMAGE, wire.IMAGE, wire.STATE), strict=True)), 'bad input packet')
    return b''.join((wire.HEADER.pack(wire.VERSION, nonce, len(text)), text, *packet[1:]))


def decode(data, role, nonce, packet):
    require(len(data) == wire.ACK.size+wire.ACTIONS, 'bad response size')
    version, echo, stamp, flag = wire.ACK.unpack_from(data)
    require(version == wire.REPLY and nonce == echo and packet.digest() == stamp.hex(), 'unmatched response')
    require((role == 'skill' and flag == 2) or (role == 'upper' and flag in (0,1)), 'wrong response role')
    block = np.frombuffer(data, '<f4', offset=wire.ACK.size).reshape(10,7).astype(np.float32, copy=True)
    require(np.isfinite(block).all() and np.abs(block).max() <= 1, 'unsafe proposal')
    return (stamp.hex(), bool(flag), block) if role == 'upper' else (stamp.hex(), block)


def terminate(proc):
    if proc.poll() is None:
        try:
            proc.kill()
        except ProcessLookupError:
            pass


@contextmanager
def guarded(proc, end):
    """Both writing a full image pair and reading the answer can block."""
    expired = Event()
    def alarm():
        expired.set()
        terminate(proc)
    left = end - perf_counter_ns()
    if left <= 0:
        raise TimeoutError('no reply budget')
    timer = Timer(left/1e9, alarm)
    timer.daemon = True
    timer.start()
    try:
        try:
            yield
        finally:
            timer.cancel()
            timer.join()
    except Exception as exc:
        if expired.is_set():
            raise TimeoutError('worker deadline') from exc
        raise
    if expired.is_set() or perf_counter_ns() >= end:
        raise TimeoutError('worker deadline')


@contextmanager
def peer(argv, role, *, timeout_ns=oc.LIMIT_NS):
    """Only launch an organizer-approved executable. The peer must not spawn child processes."""
    require(role in ('upper','skill') and type(argv) in (list,tuple) and argv and
            all(type(x) is str for x in argv) and Path(argv[0]).is_absolute(), 'absolute trusted program required')
    require(type(timeout_ns) is int and 0 < timeout_ns <= oc.LIMIT_NS, 'invalid exchange deadline')
    env = {k:os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR','TMP','TEMP','LANG') if k in os.environ}
    env.update(CUDA_VISIBLE_DEVICES='', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    # The built-in runner is CPU-only. An authorized accelerator uses an independently managed relay.
    with tempfile.TemporaryDirectory() as tmp, subprocess.Popen(
            list(argv), cwd=tmp, env=env, shell=False, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, close_fds=True, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        used = set()
        poisoned = False
        def predict(packet, end):
            nonlocal poisoned
            require(not poisoned and proc.poll() is None, 'closed or failed worker')
            poisoned = True
            nonce = secrets.token_bytes(16)
            require(nonce not in used, 'repeated challenge')
            used.add(nonce)
            with guarded(proc, min(end, perf_counter_ns()+timeout_ns)):
                data = request(packet, nonce)
                require(proc.stdin.write(data) == len(data), 'short request write')
                proc.stdin.flush()
                answer = decode(wire.exact(proc.stdout, wire.ACK.size+wire.ACTIONS), role, nonce, packet)
            poisoned = False
            return answer
        try:
            yield predict
            require(not poisoned, 'unclean worker')
            with guarded(proc, perf_counter_ns()+5_000_000_000):
                proc.stdin.close()
                require(not proc.stdout.read(1) and proc.wait() == 0, 'unsolicited output or abnormal exit')
        finally:
            terminate(proc)
            proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout):
                try:
                    stream.close()
                except BrokenPipeError:
                    pass


class BadExit(RuntimeError):
    """All commands were acknowledged, but the protocol did not close. Do not score or retry."""
    def __init__(self, row):
        super().__init__('unverified worker shutdown after delivery')
        self.record = dict(key=row['key'], plan=row['plan'], arm=row['arm'], acknowledged=row['ticks'],
                           executed=row['ticks'], stop='unverified_worker_exit', score=None)


def execute(store, registration, arm, instruction, initial, step, upper_argv, skill_argv):
    """For one registered arm. Do not release a successful receipt until both workers close."""
    clock = get_clock_info('perf_counter')
    require(clock.monotonic and not clock.adjustable and clock.resolution <= 1e-6, 'coarse wall clock')
    delivered = None
    try:
        with ExitStack() as stack:
            upper = stack.enter_context(peer(upper_argv, 'upper'))
            skill = stack.enter_context(peer(skill_argv, 'skill'))
            end = perf_counter_ns()+oc.LIMIT_NS
            delivered = oc.execute(store, registration, arm, instruction, initial, step,
                                   lambda p:upper(p, end), lambda p:skill(p, end), clock=perf_counter_ns)
    except Exception as exc:
        if delivered is not None:
            raise BadExit(delivered[1]) from exc
        raise
    return delivered
