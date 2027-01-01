"""One-use, trusted observer for the 464 eight-tick RUA control host.

No actor, sensor, deadline or simulator is created here. A routing bit and a
continuous proposal from the same reply may have different origins. Neither
is identifiable from the command values. Never infer an origin from a score.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_rua_matched as host
from vla_diag_rua_matched import ARMS, ROLES, N, H, require, sha, pin, valid, encode

VERSION = 'rua-matched-origin-1'
SOURCES = ('policy', 'fallback', 'unknown')


def plan(reg, *, brain, motor, choice):
    """Freeze sensor coverage, not a new trial. Values are booleans, not outcomes."""
    tracked = dict(brain=brain, motor=motor, choice=choice)
    require(all(type(x) is bool for x in tracked.values()), 'invalid coverage')
    require(set(reg) == {'version', 'request', 'screen', 'text', 'brain', 'motor', 'reports', 'group', 'trials'}
            and reg['version'] == host.VERSION and type(reg['reports']) is bool
            and all(valid(reg[k]) for k in ('request', 'screen', 'text', *ROLES)) and reg['brain'] != reg['motor']
            and reg['group'] == pin(['synchronized-osc', reg['request'], reg['brain'], reg['motor']])
            and reg['trials'] == {a: pin([reg['group'], a]) for a in ARMS}, 'unrecognized control plan')
    return dict(schema=VERSION, registration=reg, tracked=tracked)


def validate_origin(value, tracked):
    require(value in (SOURCES[:2] if tracked else ('unknown',)), 'inconsistent origin coverage')


def instrument(worker, role, frozen, observe, append):
    """Inside the trusted, synchronous host only, before its original deadline.

    observe(key, reply_digest) consumes an existing side-channel observation
    of THIS reply, never asks the model. Return (proposal_origin, choice_origin),
    with choice_origin=None for motor. append(row) persists exactly once. Both
    callbacks must obey the original external watchdog. No origin enters the
    policy request or affects the action. No retry after a failure.
    """
    require(role in ROLES and worker.identity == frozen['registration'][role], 'wrong worker')
    pending = None

    def prepare(packet, mode):
        nonlocal pending
        require(pending is None and (mode == role or role == 'brain' and mode == 'done'), 'wrong turn')
        key, data = worker.prepare(packet, mode)
        pending = (mode, key, sha(data))
        return key, data

    def decode(reply):
        nonlocal pending
        require(type(pending) is tuple, 'no live call')
        mode, key, request = pending
        pending = False
        result = worker.decode(reply)
        if mode != 'done':
            choice, block, _ = result
            payload = host.actions(block, horizon=H).astype('<f4', copy=False).tobytes()
            answer = sha(reply)
            motion, decision = observe(key, answer)
            validate_origin(motion, frozen['tracked'][role])
            if role == 'brain':
                require(type(choice) is bool, 'invalid routing bit')
                validate_origin(decision, frozen['tracked']['choice'])
            else:
                require(decision is None and choice is None, 'motor cannot delegate')
            append(dict(key=key, mode=role, input=request, response=answer, choice=choice,
                        block=sha(payload), rows=[sha(payload[i:i+28]) for i in range(0, len(payload), 28)],
                        motion=motion, decision=decision))
        pending = None
        return result

    return host.Worker(worker.identity, prepare, worker.exchange, decode)


def counts(values):
    c = Counter(values)
    return dict(total=len(values), **{name: c[name] for name in SOURCES})


def chain(*values):
    if 'fallback' in values:
        return 'fallback'
    return 'unknown' if 'unknown' in values else 'policy'


def audit(frozen, expected, evidence, seal):
    """Check the externally sealed sidecar and trace. Not an identity or success certificate."""
    require(valid(expected) and valid(seal) and pin(frozen) == expected and pin(evidence) == seal,
            'independent commitments do not match')
    reg, tracked = frozen['registration'], frozen['tracked']
    require(frozen == plan(reg, **tracked) and set(evidence) == {'plan', 'trace', 'events'} and
            evidence['plan'] == expected and type(evidence['events']) is list, 'different plan or evidence')
    trace = evidence['trace']
    checked = host.audit(reg, trace)
    events = evidence['events']
    unique = {r: [] for r in (*ROLES, 'choice')}
    deliveries, unused = [], []
    writes, routing = {a: [] for a in ARMS}, {a: [] for a in ARMS}
    reclaims = []
    opening = {}
    index = 0
    for i, record in enumerate(trace['rounds'][:N//H]):
        received = {}
        for call in record['calls']:
            require(index < len(events), 'missing call receipt')
            event = events[index]
            fields = ('key', 'mode', 'input', 'response', 'choice', 'block', 'rows')
            require(set(event) == {*fields, 'motion', 'decision'} and
                    encode([event[f] for f in fields]) == encode([call[f] for f in fields]), 'wrong call or block')
            index += 1
            role = call['mode']
            validate_origin(event['motion'], tracked[role])
            unique[role].append(event['motion'])
            if role == 'brain':
                validate_origin(event['decision'], tracked['choice'])
                unique['choice'].append(event['decision'])
            else:
                require(event['decision'] is None, 'unexpected choice')
            for arm in call['beneficiaries']:
                received[arm, role] = event
                deliveries.append(event['motion'])
        for arm in ARMS:
            brain, motor = received[arm, 'brain'], received[arm, 'motor']
            owner = record['dispatch'][arm]['writer']
            writes[arm].append(received[arm, owner]['motion'])
            unused.append((motor if owner == 'brain' else brain)['motion'])
            if arm not in ('fixed', 'adaptive'):
                continue
            if not i % 2:
                opening[arm] = brain
                routing[arm].append(brain['decision'])
            elif arm == 'adaptive' and opening[arm]['choice']:
                routing[arm].append(brain['decision'])
                if owner == 'brain':
                    # Keep the previously delegated action and the two routing bits distinct.
                    path = (opening[arm]['decision'], writes[arm][-2], brain['decision'], brain['motion'])
                    reclaims.append(dict(tick=i*H, opening=path[0], previous_motor=path[1],
                                         decision=path[2], motion=path[3], path=chain(*path),
                                         changed=brain['rows'] != motor['rows']))
    adaptive = checked['arms']['adaptive']
    require(index == len(events) and len(reclaims) == adaptive['reclaimed'] and
            sum(x['changed'] for x in reclaims) == adaptive['changed'], 'incomplete or additional record')
    require(len(deliveries) == 2*len(ARMS)*N//H and len(unused) == len(ARMS)*N//H and
            Counter(deliveries) == Counter(unused) + Counter(x for arm in writes.values() for x in arm),
            'delivery imbalance')
    return dict(panel='origin', plan=expected, seal=seal, tracked=tracked, score=None, pace=None,
                unique={r: counts(v) for r, v in unique.items()}, delivered=counts(deliveries), unused=counts(unused),
                arms={a: dict(writes=counts(writes[a]), routing=counts(routing[a]),
                              returns=checked['arms'][a]['returns']) for a in ARMS},
                reclaims=counts([x['path'] for x in reclaims]), details=reclaims,
                wall_ns=checked['wall_ns'], exchange_ns=checked['exchange_ns'])


def text_card(card):
    def show(row):
        return '/'.join(str(row[k]) for k in SOURCES)
    lines = ['RUA | action origin | policy/fallback/unknown | no score or pace']
    if card.get('synthetic'):
        lines.append('Artificial controls only; no model or simulation.')
    lines.extend(f"{a}: writes {show(r['writes'])}, routing {show(r['routing'])}, returns {r['returns']}"
                 for a, r in card['arms'].items())
    lines.append('Adaptive reclaim paths: ' + show(card['reclaims']))
    return '\n'.join(lines)
