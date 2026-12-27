"""Bind only registered Exam forks to the physical peer; no model or notes in the simulator."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-107-rua-frozen-feedback-recovery'))
import peer107 as peer

PIN = '8acb7366d8a846cea057b0e72a049f7af26a6def7bd11c5c253e3ee0f57720f4'
raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n', b'\n')
peer.need(peer.sha(raw) == PIN, 'wrong Exam roster')
DOC = json.loads(raw)
JOBS = DOC['jobs']
PLAN = [peer.Fork(j) for j in JOBS]
peer.need(all(t.init in (2, 3, 4) for t in PLAN), 'practice overlap')
HELLO = dict(protocol=DOC['protocol'], frozen=PIN, visual=peer.live.JAW, keys=[c.key for c in PLAN])

if __name__ == '__main__':
    peer.main(PLAN, JOBS, HELLO, __file__)
