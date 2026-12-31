"""Check controlled Direct vs Hybrid action delivery, not autonomous performance.

Strict subprofile of the single-trace 358 contract. Both processes propose the
same fixed float32 tape. Each packet digest covers the *content*, not the
instance-specific envelope. The organizer must independently bind the plan.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

GATE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-358-open-rua-hybrid-conformance'
sys.path.insert(0, str(GATE))
import open_rua_hybrid_conformance as gate
from open_rua_hybrid_conformance import digest, need, sha256_text

ROLES = ('brain', 'cerebellum')


def load(path):
    def unique(pairs):
        obj = dict(pairs)
        need(len(obj) == len(pairs), 'duplicate field')
        return obj
    data = json.loads(path.read_bytes(), object_pairs_hook=unique)
    gate.canonical(data)
    return data


def check_plan(plan, expected):
    fields = {'task', 'initial_state_sha256', 'manifest_sha256', 'commands_sha256', 'max_ticks',
              'rate_hz', 'wall_budget_ms', 'delegate_at', 'return_at'}
    need(type(plan) is dict and set(plan) == fields and digest(plan) == expected, 'unbound plan')
    gate.validate_task(plan['task'])
    for field in fields-{'task'}:
        if field.endswith('_sha256'):
            sha256_text(plan[field], field)
        else:
            need(type(plan[field]) is int and plan[field] > 0, 'invalid '+field)
    need(plan['delegate_at'] < plan['return_at'] < plan['max_ticks'], 'require direct/delegated/returned')


def validate_cell(plan, expected, data, side):
    check_plan(plan, expected)
    need(side in ('direct', 'hybrid') and type(data) is dict and
         set(data) == {'trace', 'initial_state_sha256', 'delivery'}, 'invalid cell')
    tr, rows = data['trace'], data['delivery']
    info = gate.validate_trace(tr)
    need(info['status'] == 'pass' and tr['mode'] == 'exam' and tr['max_attempts'] == 1 and
         [e['operation'] for e in tr['lifecycle']] == ['append', 'done'] and
         not info['unknown_execution'] and not info['rejected_execution'] and
         info['ticks'] == tr['max_ticks'] == plan['max_ticks'], 'only complete, confirmed single-append Exams')
    append = tr['lifecycle'][0]
    need(info['control_ms'] <= append['remaining_budget_before']-append['remaining_budget_after']+1e-9,
         'terminal debit cannot pay for action execution')
    need(data['initial_state_sha256'] == plan['initial_state_sha256'] and info['manifest_sha256'] == plan['manifest_sha256']
         and info['task_sha256'] == digest(plan['task']) and tr['rate_hz'] == plan['rate_hz'] and
         tr['wall_budget_ms'] == plan['wall_budget_ms'], 'trace is for another contract')
    need(type(rows) is list and len(rows) == info['ticks'], 'missing delivery')
    spec = gate.ActionSpec.from_mapping(tr['action_spec'])
    tape = sha256()
    for t, (tick, proof) in enumerate(zip(tr['ticks'], rows, strict=True)):
        need(tick['observation']['camera']['read_requests'] == 2, 'not exactly one request per role')
        grant = plan['delegate_at'] <= t < plan['return_at']
        owner = 'cerebellum' if side == 'hybrid' and grant else 'brain'
        need(type(proof) is dict and set(proof) == {'request_id', 'packet', 'received', 'proposed', 'applied',
                                                   'delegate', 'writer'} and proof['request_id'] == tick['request_id']
             and proof['delegate'] is grant and proof['writer'] == tick['owner'] == owner, 'wrong decision or writer')
        need(tick['handoff'] is None or tick['handoff']['expected_return'] is True, 'optional hand-back')
        packet = sha256_text(proof['packet'], 'packet')
        need(proof['received'] == dict.fromkeys(ROLES, packet), 'role-specific delivery mismatch')
        raw = gate.validate_action(tick['action'], spec)
        encoded = struct.pack(f'<{len(raw)}f', *raw)
        value = sha256(encoded).hexdigest()
        need(proof['proposed'] == dict.fromkeys(ROLES, value) and proof['applied'] == value, 'action bytes changed')
        tape.update(encoded)
    need(tape.hexdigest() == plan['commands_sha256'], 'planned tape not preserved')
    cell = {k:tr['external_policy'][k] for k in ('observation_schema_sha256', 'action_schema_sha256',
            'camera_policy_sha256', 'runtime_revision', 'policy_revision', 'service_endpoints_sha256')}
    cell.update(control_path=side, task_key=info['task_sha256'], seed_index=tr['task']['seed_index'],
                init_state_id=tr['task']['init_state_id'], initial_state_sha256=data['initial_state_sha256'],
                wall_budget_ms=tr['wall_budget_ms'], max_ticks=tr['max_ticks'], rate_hz=tr['rate_hz'])
    clocks = {k:math.fsum(r['clock'][k] for r in tr['ticks']) for k in gate.CLOCK_COMPONENTS}
    totals = {k:info[k] for k in ('ticks','camera_reads','camera_hits','handoffs','handbacks','delegated_ticks',
                                  'control_ms')}
    return cell, dict(totals, trace=digest(tr), delivery=digest(rows), clock_components_ms=clocks,
                      commands=tape.hexdigest())


def compare(plan, expected, direct, hybrid):
    left, a = validate_cell(plan, expected, direct, 'direct')
    right, b = validate_cell(plan, expected, hybrid, 'hybrid')
    need(gate.compare_direct_hybrid(left, right)['comparable'], 'metadata mismatch')
    need(direct['trace']['instance_id'] != hybrid['trace']['instance_id'], 'reused instance')
    need(not {r['request_id'] for r in direct['delivery']}.intersection(r['request_id'] for r in hybrid['delivery']),
         'request identity reused across two instances')
    changes = [t for t,(x,y) in enumerate(zip(direct['delivery'], hybrid['delivery'], strict=True))
               if x['packet'] != y['packet']]
    return dict(plan=expected, direct=a, hybrid=b, input_parity=not changes, mismatched_indices=changes,
                transport_parity=True, score_eligible=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('plan', 'direct', 'hybrid'):
        p.add_argument(name, type=Path)
    p.add_argument('--pin', required=True)
    opts = p.parse_args()
    print(json.dumps(compare(load(opts.plan), opts.pin, load(opts.direct), load(opts.hybrid)), indent=2))
