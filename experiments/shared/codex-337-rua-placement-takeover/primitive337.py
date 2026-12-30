"""Crossed placement: two motor primitives learned on a different object pair.

The entry points below never simulate a previous demonstration. The actors only
receive fitted parameters and a 333 Packet. This is an instrumented baseline,
not evidence of a model's semantic grounding or of pretraining exclusion.
"""
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
SHARED = ROOT/'experiments/shared'
OLD = SHARED/'codex-333-rua-open-control'
sys.path[:0] = [str(OLD), str(ROOT/'scripts')]
import reset333 as reset
from reset333 import read, save, pin, encode, require, valid
import reset_j2_333 as paths
import vla_diag_rua_open_control as oc
import vla_diag_atlas as atlas

SCHEMA = 'open-placement-cross-v1'
DONOR = 'living--akita_black_bowl--porcelain_mug'
TEST = 'living--akita_black_bowl--red_coffee_mug'
HISTORY = '5a1bf3071f87526e8577cb62b24947092b072e68dbfc058afce6bd0a79ec47d5'
EXAMPLES = {'ap': '3b60c8854e6651aec46b6cb81d3d91b9927399aac7ee1f3b596302379e8a49d5',
            'ar': '005f391f23000347931033193e6df3a3a67c0e2fcac892ac17682fca1e7d494c'}
REQUESTS = {'0p': '3a94b43342726b8de70aa6455060b870839b1cd0749fb0ebacd2c18bfc02ac98',
            '0r': 'c483ac95e1ba5f026fd9c593efa051761fa59c25460c5db10159cf7df9fe99d6',
            '2p': 'd672c8b39e89c83d8b0703c200066e0c8d53e42014167aaa5d49bb43726470c3',
            '2r': '159f7fb87d16890c62e9656594674e3b324892a756aaf528ded12308b85816ba'}
TEXT = {'ap': 'put the black bowl on the plate', 'ar': 'put the black bowl in the basket'}


def generated(tag):
    expected = REQUESTS[tag]
    goal = 'a'+tag[1]
    meta, bddl = atlas.SCENES[TEST].compile(int(tag[0]), goal)
    require(meta['instruction'] == TEXT[goal] and meta['bddl_sha256'] == sha256(bddl.encode()).hexdigest() == expected
            and meta['seed'] == {'0':35152353, '2':134972498}[tag[0]], 'changed request')
    return meta, bddl


def history():
    census = SHARED/'codex-031-atlas/dual_census.json'
    require(sha256(census.read_bytes().replace(b'\r\n', b'\n')).hexdigest() == HISTORY, 'changed census')
    rows = read(census)['rows']
    result = {}
    for goal, key in EXAMPLES.items():
        row, = (r for r in rows if r['key'] == key)
        require(pin(row['physical']) == row['replay'], 'unpaired historical record')
        result[goal] = row
    return result


def basis():
    phase = (np.arange(20)[:, None]+.5)*np.arange(16)[None, :]
    q = np.cos(np.pi/20*phase)*np.sqrt(2/20)
    q[:, 0] = np.sqrt(1/20)
    require(np.max(abs(q.T@q-np.eye(16))) < 1e-12, 'basis')
    return q


def fit(example):
    require(example.dtype == np.float32 and example.shape == (280, 7) and np.isfinite(example).all()
            and np.max(abs(example)) <= 1 and set(example[:, 6]) == {-1., 1.}, 'invalid demonstration')
    x = example.astype(np.float64).reshape(14, 20, 7)
    grip = np.sign(x[:, :, 6].sum(axis=1))
    require(np.all(abs(grip) == 1), 'tied gripper vote')
    return basis().T@x[:, :, :6] / 1.001, grip


def propose(weights, tick):
    require(type(tick) is int and tick in range(0, 280, 10), 'invalid query')
    coefficients, grip = weights
    phase, first = divmod(tick, 20)
    out = np.empty((10, 7))
    out[:, :6] = basis()[first:first+10]@coefficients[phase]
    out[:, 6] = grip[phase]
    return out


def sign(weights):
    total = sum(propose(weights, tick)[:, 1].sum() for tick in (140, 150))
    require(abs(total) > 1e-6, 'ambiguous route')
    return 1 if total > 0 else -1


def parameters(source):
    """Trusted fitter only. Require two historical files, regardless of outcome."""
    models, summaries = {}, {}
    for goal, receipt in history().items():
        folder = source/receipt['key']
        lock = read(folder/'lock.json')
        identifier = atlas.SCENES[DONOR].compile(0, {'ap':'ap-br', 'ar':'ar-bp'}[goal])[0]['request_id']
        require(lock['scene'] == DONOR and lock['init'] == 0 and lock['goal'] == identifier.split('--')[-1]
                and lock['key'] == receipt['key'] and encode(read(folder/'receipt.json')) == encode(receipt),
                'wrong demonstration')
        tape = np.load(folder/'actions.npy', allow_pickle=False)
        require(tape.shape == (560, 7) and tape.dtype.str == '<f4' and
                sha256(tape.tobytes()).hexdigest() == receipt['physical']['commands'], 'changed tape')
        model = models[goal] = fit(tape[:280])
        u = np.clip(np.vstack([propose(model, i) for i in range(0, 280, 10)]), -1, 1).astype('<f4')
        diff = int(np.any(u != tape[:280], axis=1).sum())
        require(diff > 0, 'unchanged playback')
        summaries[goal] = dict(key=receipt['key'], source=receipt['physical']['commands'],
                               prefix=sha256(tape[:140].tobytes()).hexdigest(), sign=sign(model),
                               fit=sha256(b''.join(a.astype('<f8').tobytes() for a in model)).hexdigest(),
                               ticks_changed=diff, command=sha256(u.tobytes()).hexdigest())
    require(summaries['ap']['prefix'] == summaries['ar']['prefix'] and
            summaries['ap']['sign'] == -summaries['ar']['sign'] and
            all(np.array_equal(propose(models['ap'], i), propose(models['ar'], i)) for i in range(0,140,10)),
            'not a matched donor pair')
    return models, summaries


def correction(t, dy, direction):
    """Use displacement, never true receiver position or the other proposal."""
    return -4.0*dy if 150 <= t <= 200 and dy*direction < -.005 else 0.


class Actor:
    def __init__(self, models, upper):
        self.models = models if upper else {'ar': models['ar']}
        self.upper = upper
        self.tick = 0
        self.anchor = None
        self.taken = False
        self.offsets = []

    def __call__(self, packet):
        goal = 'ar'
        if self.upper:
            goal, = (k for k, s in TEXT.items() if s == packet.text)
        weights = self.models[goal]
        t = self.tick
        block = propose(weights, t)
        if self.upper and 140 <= t <= 200:
            y = float(packet.arrays()[2][1])
            if t == 140:
                self.anchor = y
            delta = y-self.anchor
            self.offsets.append(delta)
            change = correction(t, delta, sign(weights))
            self.taken |= change != 0.
            block[:, 1] += change
        self.tick += 10
        command = np.clip(block, -1., 1.).astype('<f4')
        if self.upper:
            return packet.digest(), not self.taken, command
        return packet.digest(), command
