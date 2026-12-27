"""Only verified controller history may accompany the public release and terminal views."""
from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-107-rua-frozen-feedback-recovery'))
import peer107 as peer

PIN = '9efb50d9a10c1584b350dc90a9fe9b218dee9be172bca2d71867b5d7b0518fbd'
raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n',b'\n')
peer.need(peer.sha(raw) == PIN, 'wrong roster')
DOC = json.loads(raw)
JOBS = DOC['jobs']
PLAN = [peer.Fork(j) for j in JOBS]
HELLO = dict(protocol=DOC['protocol'], frozen=PIN, visual=peer.live.JAW, keys=[c.key for c in PLAN])


if __name__ == '__main__':
    peer.main(PLAN, JOBS, HELLO, __file__)
