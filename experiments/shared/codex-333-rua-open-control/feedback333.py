"""Feedback control positive control and public audit. No enrollment of trained models."""
import argparse
import gzip
from hashlib import sha256
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import reset333 as reset
from reset333 import encode, pin, require, valid
import vla_diag_rua_open_control as oc

RESET_SEAL = '87d304f35640f5ab19a30a77f00805a3b617be1c672f8173a06a480fb0402d25'
TEXT = 'put the black bowl on the plate'
CHECK = 'open-control-height-servo-v1'


def baseline():
    doc = reset.read(HERE/'reset.json')
    reset.verify(doc, RESET_SEAL)
    return doc['runs'][0]


def enrollment():
    return oc.plan(0, pin([reset.REQUEST, RESET_SEAL]), TEXT,
                   pin([CHECK, 'upper', 4, 9, 2, .08]), pin([CHECK, 'skill', 30, None, 2, .08]))


class Servo:
    """Each trusted actor has its own initial z; does not see role, trial or tick."""
    def __init__(self, upper):
        self.upper = upper
        self.reference = None

    def __call__(self, packet):
        z = float(packet.arrays()[2][2])
        if self.reference is None:
            self.reference = z
        raised = z - self.reference
        goal = .004 if self.upper else .030
        block = np.zeros((10, 7), dtype=np.float32)
        block[:, 2] = max(-.08, min(.08, 2*(goal-raised)))
        block[:, 6] = -1
        if self.upper:
            return packet.digest(), raised < .009, block
        return packet.digest(), block


class DecisionView:
    """The trusted host first asks for pixels during packet preparation, never in dispatch."""
    def __init__(self, raw, load):
        self.raw = raw
        self.load = load
        self.pair = None

    def __getitem__(self, key):
        if key in oc.INPUTS[:2]:
            if self.pair is None:
                self.pair = self.load()
            return self.pair[key]
        require(key in oc.INPUTS[2:], 'unavailable channel')
        return self.raw[key]


def evidence(physical, states, ee, commands):
    require(len(states) == len(ee) == len(commands) == oc.TICKS and
            all(valid(x) for x in states) and states[-1] == physical['end'] and
            pin(states) == physical['states_sha256'], 'incomplete state trace')
    require(commands.shape == (oc.TICKS, 7) and commands.dtype == np.float32 and
            np.isfinite(commands).all() and np.abs(commands).max() <= 1 and
            sha256(commands.astype('<f4').tobytes()).hexdigest() == physical['commands_sha256'], 'wrong tape')
    xyz = np.asarray(ee, dtype='<f8')
    require(xyz.shape == (oc.TICKS, 3) and np.isfinite(xyz).all(), 'incomplete proprioception')
    require(physical['actuation'] is None, 'unexpected actuation fault')
    return dict(physical=physical, state_trace=states, ee_sha256=sha256(xyz.tobytes()).hexdigest(),
                action_trace=pin(oc._fingerprints(commands)))


def component(wire, row, first):
    require(set(row) == {'online', 'replay', 'capture_ns', 'initial_packet', 'reset'}, 'bad component')
    ev = row['online']
    require(valid(row['replay']) and pin(ev) == row['replay'], 'replay differs')
    require(row['reset'] == RESET_SEAL and first == row['initial_packet'] == wire['rows'][0]['packet'],
            'wrong handover')
    stamps = row['capture_ns']
    require(type(stamps) is list and len(stamps) == 28 and all(type(s) is int and 0 < s <= q['ns']['packet']
            for s, q in zip(stamps, wire['rows'], strict=True)), 'camera charge outside packet')
    phys = ev['physical']
    states = ev['state_trace']
    require(type(states) is list and len(states) == oc.TICKS and all(valid(s) for s in states) and
            valid(ev['ee_sha256']) and pin(states) == phys['states_sha256'] and states[-1] == phys['end'],
            'bad states')
    require(valid(phys['commands_sha256']) and ev['action_trace'] == pin(
        [h for query in wire['rows'] for h in query['applied']]), 'unbound action stream')
    process = phys['process']
    term, quality = process['terminal'], process['quality']
    start = term['strict_first']
    require(start is None or type(start) is int and 10 <= start <= 280, 'bad first strict')
    followed = start is not None and start <= 260
    require(term['followed'] is followed and (type(term['strict20']) is bool if followed else
            term['strict20'] is None), 'invalid follow-up denominator')
    require(phys['actuation'] is None and process['protocol'] == 'atlas-process-v1' and term['horizon'] == 280 and
            type(term['goal_maintained']) is bool and term['goal_maintained'] is phys['endpoint']['predicates']['ap']
            and type(term['strict']) is bool and term['strict'] is (term['goal_maintained'] and
            not term['terminal_contact_steps']) and (not term['strict'] or start is not None) and
            quality['tolerant'] is (term['goal_maintained'] and process['targets_released'] and
            process['collateral']['minimal_effect']), 'inconsistent endpoint')
    return dict(capture_pairs=len(stamps), capture_inside_packet_ns=sum(stamps),
                **{k:term[k] for k in ('goal_maintained','touch_first','grasp_first','strict_first','strict',
                                      'followed','strict20','other_run3')},
                tolerant=quality['tolerant'], other_touch_ticks=process['collateral']['contact_ticks'])


def separation(left, right):
    # Scalar distances only; never include absolute positions. Round upwards to preserve > 1 mm.
    require(len(left) == len(right) == oc.TICKS, 'bad path length')
    return [math.ceil(math.dist(a, b)*1e9) for a, b in zip(left, right, strict=True)]


def compare(left, right, distances, prefix):
    require(type(distances) is list and len(distances) == oc.TICKS and
            all(type(n) is int and n >= 0 for n in distances), 'bad scalar distances')
    different = [i for i, (a, b) in enumerate(zip(left, right, strict=True)) if a != b]
    require(not any(distances[:prefix]) and (not different or different[0] >= prefix),
            'physical divergence before command divergence')
    return dict(first_state_difference=different[0] if different else None,
                state_differences=len(different), first_over_mm=next((i for i, n in enumerate(distances)
                if n > 1_000_000), None), peak_mm=max(distances)/1e6, final_mm=distances[-1]/1e6)


def verify(doc, seal):
    require(valid(seal) and pin(doc) == seal and set(doc) == {'schema', 'wire', 'physics', 'distance_nm'}
            and doc['schema'] == CHECK, 'wrong feedback seal')
    wire, physics = doc['wire'], doc['physics']
    card = oc.verify(wire, pin(enrollment()), pin(wire))
    require(set(physics) == set(oc.ARMS) and set(doc['distance_nm']) == set(card['comparisons']),
            'missing physical evidence')
    first = baseline()['packet']
    for item in wire['arms']:
        role = item['arm']
        card['arms'][role].update(component(item, physics[role], first))
    for name, contrast in card['comparisons'].items():
        a, b = name.split('__')
        traces = [physics[role]['online']['state_trace'] for role in (a, b)]
        contrast.update(compare(*traces, doc['distance_nm'][name], contrast['shared_command_prefix']))
        contrast['endpoint_changes'] = [key for key in ('goal_maintained', 'strict', 'tolerant')
                                        if card['arms'][a][key] != card['arms'][b][key]]
    return dict(schema=CHECK, seal=seal, wire_plan=card['plan'], arms=card['arms'],
                comparisons=card['comparisons'], replay_commitments_matched=4, score=None)


def read_gzip(path):
    with gzip.open(path, 'rb') as f:
        data = f.read(1_000_001)
    require(len(data) <= 1_000_000, 'oversized document')
    import json
    doc = json.loads(data)
    require(encode(doc)+b'\n' == data, 'not a canonical receipt')
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('--seal', required=True)
    args = parser.parse_args()
    print(encode(verify(read_gzip(args.receipt), args.seal)).decode('ascii'))
