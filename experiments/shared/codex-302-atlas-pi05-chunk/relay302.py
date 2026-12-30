"""One in-memory relay with a wall-clock deadline for two *owned* binary subprocesses.

No endpoint selection or launch. The caller supplies distinct, already started
processes, stderr directed to private files, buffered binary pipes and a registered
plan. Killing local transports does not certify remote termination or allow reissue.
Each remote role must have its own deadline, attempt lock and exit receipt.
"""
import math
from pathlib import Path
import subprocess
import sys
from threading import Event, Timer

sys.path.insert(0,str(Path(__file__).resolve().parent))
import paired302 as protocol


def relay(roster, assignment, host, worker, *, timeout):
    """Consume both transports exactly once. Return commitments only on two clean exits."""
    peers = (host,worker)
    if type(timeout) not in (int,float) or not math.isfinite(timeout) or not 0<timeout<=86400:
        raise ValueError('a finite positive relay deadline in seconds is required')
    if host is worker or not all(isinstance(p,subprocess.Popen) and p.stdin is not None and
                                p.stdout is not None and p.stderr is None and not p.text_mode for p in peers):
        raise ValueError('two owned, binary subprocess pipes and separate stderr files required')
    expired = Event()

    def terminate():
        for p in peers:
            if p.poll() is None:
                try:
                    p.kill()
                except ProcessLookupError:
                    pass

    def alarm():
        expired.set()
        terminate()

    timer = Timer(timeout,alarm)
    timer.daemon = True
    timer.start()
    try:
        try:
            record = protocol.bridge(roster,assignment,host,worker)
            status = tuple(p.wait() for p in peers)
            if status!=(0,0):
                raise RuntimeError(f'unclean transport exits {status}')
        finally:
            timer.cancel()
            timer.join()
            terminate()
            for p in peers:
                p.wait(timeout=10)
                for stream in (p.stdin,p.stdout):
                    try:
                        stream.close()
                    except BrokenPipeError:
                        pass
    except Exception as exc:
        if expired.is_set():
            raise TimeoutError('relay expired; do not reissue') from exc
        raise
    if expired.is_set():
        raise TimeoutError('relay expired; do not reissue')
    return record
