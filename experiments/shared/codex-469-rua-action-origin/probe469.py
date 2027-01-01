"""Artificial matched controller pairs with equal outputs but distinct decoder branches."""
from itertools import count
from unittest.mock import patch
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-464-rua-matched-live-fanout')]
import test_matched464 as fixture
from vla_diag_rua_action_origin import audit, host, instrument, plan, pin, sha, require

# Zero-based call number within one role, NOT the number of proposal deliveries.
CASES = {'policy': None, 'skill': ('motor', 0), 'unused': ('motor', 1),
         'direct': ('brain', 2), 'choice': ('choice', 2), 'blind': None}


class Probe(fixture.Fixture):
    def __init__(self, case, tie=False):
        super().__init__(fault='tie' if tie else None)
        self.injection = CASES[case]
        self.visible = case != 'blind'
        self.counter = {role: count() for role in host.ROLES}
        self.inbox = {}
        self.tie = tie

    def decode(self, raw):
        mode, _, _ = json.loads(raw)
        if mode == 'done':
            return super().decode(raw)
        slot = next(self.counter[mode])
        key = pin([mode, sha(raw)])  # Only the fixture echoes the entire query.
        choice, block, duration = super().decode(raw)
        motion = decision = 'policy'
        if self.injection == (mode, slot):
            # A fixed replacement controller, independent of the policy proposal.
            block = np.zeros((8, 7), dtype=np.float32)
            block[0, 1] = -0.
            block[:, 6] = np.arange(8)/8 - .375
            if mode == 'brain' and not self.tie:
                block[3:, 0] = .25
            motion = 'fallback'
        if mode == 'brain' and self.injection == ('choice', slot):
            choice, decision = False, 'fallback'
        if not self.visible:
            motion = decision = 'unknown'
        self.inbox[key, sha(raw)] = (motion, decision if mode == 'brain' else None)
        return choice, block, duration


def fixture_run(case, *, tie=False):
    demo = Probe(case, tie)
    tracked = demo.visible
    spec = plan(demo.reg, brain=tracked, motor=tracked, choice=tracked)
    rows = []
    demo.workers = {r: instrument(w, r, spec, lambda k, h: demo.inbox.pop((k, h)), rows.append)
                    for r, w in demo.workers.items()}
    # Fake deterministic clock, only to compare transport ledgers byte-for-byte.
    now = count(1, 100).__next__
    with patch('vla_diag_rua_hybrid.perf_counter_ns', now):
        trace = demo.run(clock=now)
    terminal = sum(json.loads(raw)[0] == 'done' for raw in demo.sent)
    require(not demo.inbox and len(rows) == len(demo.sent) - terminal, 'lost origin or duplicate proposal')
    return spec, dict(plan=pin(spec), trace=trace, events=rows)


def exercise():
    tables = {}
    history = set()
    for case in CASES:
        spec, ev = fixture_run(case)
        history.add(pin(ev['trace']))
        out = audit(spec, pin(spec), ev, pin(ev))
        tables[case] = dict(plan=pin(spec), seal=pin(ev), calls=out['unique'], delivered=out['delivered'],
                            unused=out['unused'], writes={k: r['writes'] for k, r in out['arms'].items()},
                            first_reclaim=out['details'][0], reclaims=out['reclaims'])
    require(len(history) == 1, 'controls were not matched')
    return dict(synthetic=True, models=0, physical_trials=0, pace=None, score=None,
                trace=history.pop(), cases=tables)


if __name__ == '__main__':
    report = exercise()
    path = HERE/'results.json'
    if sys.argv[1:] == ['--save']:
        with path.open('xb') as f:
            f.write((json.dumps(report, sort_keys=True, indent=2) + '\n').encode())
    require(json.loads(path.read_bytes()) == report, 'different result')
    print('synthetic only', pin(report), 'common trace', report['trace'])
    for k, v in report['cases'].items():
        print(k, v['delivered'], v['unused'], v['reclaims'])
