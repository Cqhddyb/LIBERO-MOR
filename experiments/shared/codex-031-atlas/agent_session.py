"""AT09e: data-only local tool decisions. No environment imports, rewards or task IDs."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time

import agent_protocol as wire
from agent_protocol import require

HERE = Path(__file__).resolve().parent


def gate(path):
    raw = path.read_bytes().replace(b'\r\n', b'\n')
    doc = json.loads(raw)
    require(wire.encode(wire.audit(doc['info'], doc['pairs'])) + b'\n' == raw, 'synthetic check')
    return doc['info'], wire.digest(raw)


def receive(stream, timeout):
    require(select.select([stream], [], [], timeout)[0], 'worker timeout')
    line = stream.readline(4097)
    require(len(line) <= 4096 and line.endswith(b'\n'), 'missing or oversized worker response')
    value = json.loads(line)
    require(wire.encode(value) + b'\n' == line, 'unexpected response encoding')
    return value


@contextmanager
def worker(entry, runtime, gpu, expected):
    """The caller owns the trusted local binary. Never give a policy the host's PYTHONPATH."""
    entry, runtime = entry.resolve(strict=True), runtime.resolve(strict=True)
    for f in ('agent_worker.py', 'agent_protocol.py'):
        require((entry.parent/f).read_bytes() == (HERE/f).read_bytes(), 'worker code drift')
    require(entry.name == 'agent_worker.py' and entry.parent != HERE and isinstance(gpu, int) and gpu >= 0)
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG') if k in os.environ}
    env.update(PYTHONPATH=str(runtime/'deps'), PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
               HF_HOME=str(runtime/'hf'), CUDA_VISIBLE_DEVICES='', TRANSFORMERS_VERBOSITY='error',
               HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1',
               MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    argv = [sys.executable, str(entry), '--serve', '--gpu', str(gpu), '--checkpoint', str(runtime/'qwen')]
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=entry.parent,
                          env=env, close_fds=True) as proc:
        try:
            require(receive(proc.stdout, 240) == expected, 'different worker profile')

            def call(packet):
                require(0 < len(packet) < 526000 and b'\n' not in packet)
                proc.stdin.write(packet + b'\n')
                proc.stdin.flush()
                return receive(proc.stdout, 90)

            yield call
            proc.stdin.write(b'QUIT\n')
            proc.stdin.flush()
            require(proc.wait(timeout=45) == 0, 'unclean worker exit')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


class Decisions:
    """Memoize exact bytes, including history, not a rounded proprioceptive readout."""
    def __init__(self, call):
        self.call, self.cache = call, {}

    def decide(self, stage, packet, clock):
        query = wire.digest(packet)
        reused = query in self.cache
        wait_ns = 0
        if not reused:
            if stage == 3:  # after the last action clock mark, not part of execution
                start = time.perf_counter_ns()
                reply = self.call(packet)
                wait_ns = time.perf_counter_ns() - start
            else:
                reply = clock.synchronous(self.call, packet)
                a, b = clock.requests_ns[-1]
                wait_ns = b-a
            wire.check(stage, reply)
            require(reply['query'] == query, 'answer to a different request')
            self.cache[query] = packet, reply
        original, reply = self.cache[query]
        require(packet == original, 'input digest collision')
        return dict(reply=reply, reused=reused, wait_ns=wait_ns)


def check_decision(stage, record, seen):
    require(set(record) == {'reply', 'reused', 'wait_ns', 'opening', 'rgb'})
    reply = record['reply']
    wire.check(stage, reply)
    key = reply['query']
    require(type(record['opening']) is float and 0 <= record['opening'] <= 1)
    require(len(record['rgb']) == 2 and all(re.fullmatch('[0-9a-f]{64}', s) for s in record['rgb']))
    require(record['reused'] is (key in seen) and type(record['wait_ns']) is int, 'false cache accounting')
    identity = [stage, record['opening'], record['rgb'], reply]
    if key in seen:
        require(seen[key] == identity and record['wait_ns'] == 0, 'changed cached decision')
    else:
        require(record['wait_ns'] >= 1e6 * reply['ms'], 'worker time exceeds round trip')
        seen[key] = identity
