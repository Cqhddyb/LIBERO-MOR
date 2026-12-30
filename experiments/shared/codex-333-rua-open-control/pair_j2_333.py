"""Offline audit of four permissions x two actuator doses. No simulator imports."""
import argparse
from itertools import combinations
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import feedback333 as fb
import reset_j2_333 as j2
from feedback333 import oc
from reset333 import encode, pin, read, require, valid

SCHEMA = 'open-control-j2-factorial-v1'
BASE = '12ce371c7c13bd3a89dae19576ac6f1bd7096a632e49c8aee4fdad42b993e4e9'
ORDER = ('ZA', 'HC', 'HD', 'ZB', 'ZC', 'HA', 'HB', 'ZD')
ROLES = dict(zip('ABCD', oc.ARMS, strict=True))
LEVELS = {'Z':0, 'H':1}


def baseline():
    doc = read(HERE/'j2_start.json')
    j2.verify(doc, BASE)
    return doc['runs'][0]


def registration(level):
    dose = LEVELS[level]
    source = pin([SCHEMA, j2.REQUEST, BASE, 'shoulder', 11, 6, dose])
    actors = fb.enrollment()
    return oc.plan(2*dose, source, j2.TEXT, actors['upper'], actors['skill'])


def ticket(tag):
    require(tag in ORDER, 'unknown trial')
    reg, arm = registration(tag[0]), ROLES[tag[1]]
    return dict(tag=tag, registration=reg, arm=arm, key=oc.trial_key(reg, arm), dose=LEVELS[tag[0]])


def pairs():
    for level in LEVELS:
        for a, b in combinations(ROLES, 2):
            yield level+a, level+b
    for role in ROLES:
        yield 'Z'+role, 'H'+role


def tracking(nm):
    # Each element is ceil(Euclidean distance in metres * 1e9), not a signed coordinate.
    require(type(nm) is list and len(nm) == 280 and all(type(n) is int and n >= 0 for n in nm), 'invalid distances')
    outside = [n > 1_000_000 for n in nm]
    first = next((i for i, v in enumerate(outside) if v), None)
    back = None if first is None else next((i for i in range(first+10, 280) if not any(outside[i-9:i+1])), None)
    return dict(first_over_mm=first, back10_end=back,
                later_outside=None if back is None else any(outside[back+1:]),
                peak_mm=max(nm)/1e6, final_mm=nm[-1]/1e6, ticks_over_mm=sum(outside))


def actuator(stats, dose):
    require(stats['mode'] == 'shoulder' and stats['ticks'] == 280 and
            type(stats['substeps']) is int and stats['substeps'] > 0 and
            stats['triggers'] == list(range(11,17)) and stats['J2_modulations'] == 6*stats['substeps'] and
            stats['push_substeps'] == 0 and stats['force_y_N'] == 0, 'wrong actuation window')
    req, sent, delta = (stats[k] for k in ('max_abs_requested_Nm', 'max_abs_sent_Nm', 'max_abs_torque_delta_Nm'))
    require(all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in (req, sent, delta)) and
            sent == req*(.8 if dose else 1.) and math.isclose(delta, req-sent, abs_tol=1e-12, rel_tol=1e-12) and
            (dose or delta == 0), 'wrong J2 dose')
    return delta


def outcome(phys):
    p, end = phys['process'], phys['endpoint']
    term, quality = p['terminal'], p['quality']
    names = ('ap','ar','bp','br')
    window = end['window']
    require(type(window) is list and len(window) == 4 and
            all(type(col) is str and len(col) == 10 and set(col) <= set('0123') for col in window), 'atom windows')
    pred = {k:set(col) <= set('13') for k, col in zip(names, window, strict=True)}
    support = {k:set(col) == {'3'} for k, col in zip(names, window, strict=True)}
    require(encode(pred) == encode(end['predicates']) and encode(support) == encode(end['supported']) and
            end['language'] is None and term['goal_maintained'] is pred[j2.GOAL], 'wrong primary goal')
    first = term['strict_first']
    require(first is None or type(first) is int and 10 <= first <= 280, 'invalid first strict')
    follow = first is not None and first <= 260
    require(term['followed'] is follow and (type(term['strict20']) is bool if follow else term['strict20'] is None),
            'follow-up not observed')
    require(term['horizon'] == 280 and p['protocol'] == 'atlas-process-v1' and
            term['strict'] is (pred[j2.GOAL] and not term['terminal_contact_steps']) and
            (not term['strict'] or first is not None) and
            quality['tolerant'] is (pred[j2.GOAL] and p['targets_released'] and p['collateral']['minimal_effect']),
            'endpoint conflict')
    return dict(**{k:term[k] for k in ('touch_first','grasp_first','strict_first','other_run3','strict',
                                       'goal_maintained','followed','strict20')},
                tolerant=quality['tolerant'], other_touch_ticks=p['collateral']['contact_ticks'],
                supported=support[j2.GOAL])


def audit_trial(tag, row, initial):
    request = ticket(tag)
    require(set(row) == {'tag','wire','online','replay','camera_ns','start'} and
            row['tag'] == tag and row['start'] == BASE, 'trial ID or start')
    wire = row['wire']
    stats = oc.audit_arm(request['registration'], wire)
    require(wire['arm'] == request['arm'] and wire['key'] == request['key'] and
            wire['rows'][0]['packet'] == initial, 'different first query')
    ns = row['camera_ns']
    require(type(ns) is list and len(ns) == 28 and all(type(n) is int and 0 < n <= q['ns']['packet']
            for n, q in zip(ns, wire['rows'], strict=True)), 'camera cost outside packet')
    ev = row['online']
    require(set(ev) == {'physical','states','applied','ee','joint'} and pin(ev) == row['replay'], 'unpaired replay')
    physical, states = ev['physical'], ev['states']
    require(type(states) is list and len(states) == 280 and all(valid(v) for v in states) and
            pin(states) == physical['states_sha256'] and physical['end'] == states[-1] and
            all(valid(ev[k]) for k in ('ee','joint')) and valid(physical['commands_sha256']) and
            ev['applied'] == pin([h for q in wire['rows'] for h in q['applied']]), 'mismatched traces')
    delta = actuator(physical['actuation'], request['dose'])
    return dict(**stats, **outcome(physical), camera_pairs=len(ns), camera_in_packet_ns=sum(ns),
                peak_torque_change_Nm=delta)


def cross(left, right, joint, nm):
    """At command index 10 the actuator can diverge despite identical packets and actions."""
    a, b = [row['wire']['rows'] for row in (left, right)]
    states = [row['online']['states'] for row in (left, right)]
    fields = ('packet','upper','skill','delegate','writer','applied')
    first = {k:next((q['tick'] for q, r in zip(a,b,strict=True) if q[k] != r[k]), None) for k in fields}
    require(all(x is None or x >= 20 for x in first.values()), 'changed first two queries')
    require(type(joint) is list and len(joint) == 20 and all(type(x) in (int, float) and math.isfinite(x)
            and x >= 0 for x in joint) and not any(joint[:10]), 'pre-trigger joint disagreement')
    motion = fb.compare(*states, nm, 10)
    motion.update(tracking(nm))
    peak = max(joint[10:])
    applied = [[v for q in group for v in q['applied']] for group in (a,b)]
    first['applied'] = next((i for i, (x,y) in enumerate(zip(*applied, strict=True)) if x != y), None)
    return dict(**motion, first_changed=first, j2_peak_11_20_rad=peak, effective_j2=peak >= .001,
                same_commands_peak_11_20_mm=max(nm[10:20])/1e6,
                queries_changed_delegation=sum(q['delegate'] != r['delegate'] for q,r in zip(a,b,strict=True)),
                writer_ticks_changed=10*sum(q['writer'] != r['writer'] for q,r in zip(a,b,strict=True)))


def verify(doc, seal):
    require(valid(seal) and pin(doc) == seal and set(doc) == {'schema','trials','distances_nm','joint_rad'} and
            doc['schema'] == SCHEMA and type(doc['trials']) is list and
            [r['tag'] for r in doc['trials']] == list(ORDER), 'missing, reordered or unsealed trials')
    require(set(doc['distances_nm']) == {a+'_'+b for a,b in pairs()} and
            set(doc['joint_rad']) == set(ROLES), 'incomplete contrasts')
    rows = {r['tag']:r for r in doc['trials']}
    first = baseline()['packet']
    trials = {tag:audit_trial(tag, row, first) for tag, row in rows.items()}
    for level in LEVELS:
        wire = dict(registration=registration(level), arms=[r['wire'] for tag,r in rows.items() if tag[0] == level])
        oc.verify(wire, pin(wire['registration']), pin(wire))
    results = {}
    for a, b in pairs():
        left, right = rows[a], rows[b]
        name = a+'_'+b
        nm = doc['distances_nm'][name]
        if a[0] == b[0]:
            result = oc._contrast(left['wire']['rows'], right['wire']['rows'])
            result.update(fb.compare(left['online']['states'], right['online']['states'], nm,
                                     result['shared_command_prefix']))
        else:
            result = cross(left, right, doc['joint_rad'][a[1]], nm)
        result['endpoints_changed'] = [k for k in ('strict','tolerant','goal_maintained')
                                       if trials[a][k] != trials[b][k]]
        results[name] = result
    return dict(schema=SCHEMA, seal=seal, trials=trials, comparisons=results, replay_commitments_matched=8,
                starts=1, score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('evidence', type=Path)
    cli.add_argument('--seal', required=True)
    args = cli.parse_args()
    print(encode(verify(fb.read_gzip(args.evidence), args.seal)).decode('ascii'))
