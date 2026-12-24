"""Design and blind allocation of the dev-only route x demonstration experiment."""
from __future__ import annotations

from hashlib import sha256
import math
import random

from dev_corpus import HORIZON, assignments, target_id
from dev_home import DEV, require

SEEDS = (60701, 60702, 60703)
BUDGETS = (450, 1200)
ARMS = ('A0D0', 'A0D1', 'A1D0', 'A1D1')
MICRO = 8
ACCUM = 2
CHUNK = 50


def prompt(t):
    require(type(t) is int and 0 <= t < 3, 'Dev targets only')
    return 'pick up the ' + DEV[t].replace('_', ' ') + ' and place it in the basket'


def batch_schedule(seed):
    """The same streams per seed and source in every arm, including padding positions.

    Pair each D1-swapped group to an unchanged group from the same source. A group
    pair always receives the same step in that pass. Both requests are adjacent.
    Output: batches of 8 (trajectory index in D0 or D1, 0-based time).
    """
    require(seed in SEEDS, 'Unregistered seed')
    rng = random.Random(seed)
    d1 = assignments('D1')
    blocks = []
    for t in range(3):
        ix = [[j for j in range(0, len(d1), 2) if d1[j][0] == t and d1[j][2] == k]
              for k in ('original','swapped')]
        blocks.extend((a, b, rng.sample(range(HORIZON), HORIZON)) for a, b in zip(*ix, strict=True))
    require(len(blocks) == 30, 'Pairing')
    for turn in range(BUDGETS[-1]*MICRO*ACCUM // 120):
        rng.shuffle(blocks)
        for index in range(0, len(blocks), 2):
            yield [(item, times[turn]) for a, b, times in blocks[index:index+2] for item in (a, a+1, b, b+1)]


def learning_rate(step):
    require(type(step) is int and 1 <= step <= BUDGETS[-1], 'Step')
    if step <= 120:
        return 1e-5 * step / 120
    return 1e-6 + 4.5e-6 * (1 + math.cos(math.pi * (step-120) / (BUDGETS[-1]-120)))


def schedule_digest(seed, limit):
    require(limit in BUDGETS, 'Budget')
    import itertools
    return sha256(b''.join(bytes(v) for batch in itertools.islice(batch_schedule(seed), limit*ACCUM)
                           for v in batch)).hexdigest()


def padding(start):
    require(type(start) is int and 0 <= start < HORIZON, 'Chunk start')
    return max(0, start + CHUNK - HORIZON)


def request(key):
    return prompt(target_id(key))
