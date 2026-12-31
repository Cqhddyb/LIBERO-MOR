"""A one-camera, two-process host. A fixed tape is an instrument, not a model."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from threading import Timer
from time import perf_counter_ns as now

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import vla_diag_rua_path_parity as parity
from vla_diag_rua_path_parity import ROLES, digest, gate, need

POLICY = HERE/'policy.py'
N, LIMIT = 280, 120_000_000_000
CAMERA = dict(mode='one_capture_shared_packet', max_physical_reads_per_tick=1,
              count_acquisition_in_control_clock=True)
ACTION = gate.ActionSpec(('dx','dy','dz','dax','day','daz','grip'), (-1.,)*7, (1.,)*7)
TIMES = ('control', 'acquisition', 'camera', 'brain', 'cerebellum', 'dispatch')


def source_pin(path):
    return digest(path.read_bytes().replace(b'\r\n', b'\n'))


def manifest():
    return dict(entrypoint='policy.py', policy_class='Policy', base_class='BasePolicy',
                runtime_revision='isolated-binary-pipes-v1@'+source_pin(Path(__file__)),
                policy_revision='fixed-osc-tape@'+source_pin(POLICY), observation_keys=['language', 'front'],
                observation_schema_sha256=digest(['utf8', 'rgb8-256x256-native-agentview']),
                action_schema_sha256=ACTION.sha256, camera_policy_sha256=digest(CAMERA),
                service_endpoints_sha256=digest(['local-pipe', *ROLES]), reset_policy='budget_monotone_same_seed_replay')


def contract(task, start, tape):
    return dict(task=task, initial_state_sha256=start, manifest_sha256=digest(manifest()), commands_sha256=tape,
                max_ticks=N, rate_hz=20, wall_budget_ms=120000, delegate_at=120, return_at=150)


def exchange(proc, payload):
    need(proc.stdin.write(payload) == len(payload), 'short pipe write')
    proc.stdin.flush()
    line = proc.stdout.readline(8192)
    need(line.endswith(b'\n'), 'unresolved worker')
    return json.loads(line)


def stop(procs):
    for p in procs.values():
        if p.poll() is None:
            p.kill()


@contextmanager
def workers(folder, key, tape):
    """Separate interpreters in empty private folders; not a security sandbox."""
    # The Windows venv executable can be a PID-changing redirector. These
    # standard-library-only workers must be the processes we actually supervise.
    interpreter = getattr(sys, '_base_executable', sys.executable)
    procs = {}
    alarm = Timer(150, stop, (procs,))
    try:
        for who in ROLES:
            unit = folder/who
            unit.mkdir()
            with (unit/'policy.py').open('xb') as out:
                out.write(POLICY.read_bytes())
            procs[who] = subprocess.Popen([interpreter, '-I', '-S', '-B', 'policy.py'], cwd=unit,
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        alarm.start()
        need(len({p.pid for p in procs.values()} | {os.getpid()}) == 3, 'processes not isolated')
        for who, proc in procs.items():
            ready = exchange(proc, gate.canonical(dict(who=who, instance=key))+b'\n'+tape)
            need(ready == dict(who=who, instance=key, pid=proc.pid, tape=digest(tape)), 'tape or identity mismatch')
        yield procs
        for proc in procs.values():
            proc.stdin.close()
            need(proc.wait(timeout=10) == 0 and not proc.stdout.read(1), 'unexpected worker exit')
    finally:
        alarm.cancel()
        stop(procs)
        for proc in procs.values():
            proc.wait(timeout=10)
            proc.stdin.close()
            proc.stdout.close()


def ask(proc, who, payload, t, key, packet, native):
    reply = exchange(proc, payload)
    need(type(reply) is dict and set(reply) == {'pid','who','instance','tick','packet','command','delegate'} and
         reply['pid'] == proc.pid and reply['who'] == who and reply['instance'] == key and reply['packet'] == packet
         and reply['tick'] == t and reply['delegate'] is (who == 'brain' and 120 <= t < 150), 'worker reply mismatch')
    raw = struct.pack('<7f', *gate.validate_action(reply['command'], ACTION))
    need(raw == native, 'proposal changed in transit')
    return reply, raw


def tick_record(key, t, policy, proof, selected, ns, grant):
    """Project an actual completed dispatch onto the 358 contract; no invented captures."""
    prefix = f'{key}:{t}:'
    stamp = dict(instance_id=key, tick=t, snapshot_id=prefix+'snapshot', source_stamp=prefix+'source')
    camera = dict(tick=t, physical_reads=1, cache_hits=1, read_requests=2, capture_id=prefix+'capture',
                  physical_read_id=prefix+'read', frame_ids=[prefix+'rgb']*2,
                  fresh_capture=True, charged_to_control_clock=True)
    observation = dict(**stamp, observation_schema_sha256=policy['observation_schema_sha256'],
                       available_keys=policy['observation_keys'], consumers=dict.fromkeys(ROLES, stamp), camera=camera)
    clock = {k+'_ms':v/1e6 for k,v in zip(TIMES,ns,strict=True) if k != 'camera'}
    clock['clock_basis'] = 'acquisition+brain+cerebellum+dispatch'
    return dict(tick=t, request_id=proof['request_id'], source_stamp=stamp['source_stamp'],
                control_path='delegated' if selected['who'] == 'cerebellum' else 'direct', owner=selected['who'],
                observation=observation, clock=clock, action=selected['command'], handoff=grant,
                execution_status='executed')


def interact(procs, spec, key, side, text, tape, capture, advance):
    """capture(t) -> immutable front bytes, camera ns; advance(t,cmd) -> applied bytes."""
    need(len(tape) == 28*N and digest(tape) == spec['commands_sha256'] and side in ('hybrid','direct')
         and '\x00' not in text, 'invalid input')
    policy = manifest()
    need(digest(policy) == spec['manifest_sha256'], 'adapter changed')
    proof, ticks, ledger, front = [], [], [], []
    owner = 'brain'
    begin = prior = now()
    for t in range(N):
        acquire = now()
        rgb, camera_ns = capture(t)
        need(type(rgb) is bytes and len(rgb) == 256*256*3, 'front shape')
        front.append(digest(rgb))
        packet = digest(text.encode('utf-8')+b'\x00'+rgb)
        payload = gate.canonical(dict(instance=key, tick=t, text=text))+b'\n'+rgb
        native = tape[t*28:(t+1)*28]
        a = now()
        brain = ask(procs['brain'], 'brain', payload, t, key, packet, native)
        b = now()
        skill = ask(procs['cerebellum'], 'cerebellum', payload, t, key, packet, native)
        c = now()
        ask_skill = brain[0]['delegate']
        selected, command = skill if side == 'hybrid' and ask_skill else brain
        grant = None
        if selected['who'] != owner:
            grant = dict(direction=owner+'_to_'+selected['who'], token=key+':grant', expected_return=True)
            owner = selected['who']
        need(c-begin < LIMIT and command == native, 'late or changed dispatch')
        applied = advance(t, command)
        need(type(applied) is bytes and applied == command, 'unconfirmed native dispatch')
        end = now()
        need(end-begin < LIMIT and 0 < camera_ns <= a-acquire, 'wall budget or camera charge')
        ns = [end-prior, a-acquire, camera_ns, b-a, c-b, end-c]
        prior = end
        row = dict(request_id=f'{key}:{t}', packet=packet, writer=selected['who'], delegate=ask_skill,
                   applied=digest(applied), received={r[0]['who']:r[0]['packet'] for r in (brain, skill)},
                   proposed={r[0]['who']:digest(r[1]) for r in (brain, skill)})
        ticks.append(tick_record(key, t, policy, row, selected, ns, grant))
        proof.append(row)
        ledger.append(ns)
    wall = now()-begin
    need(wall < LIMIT and owner == 'brain', 'return or clock failure')
    remaining = (LIMIT-wall)/1e6
    lifecycle = [dict(operation='append', remaining_budget_before=120000, remaining_budget_after=remaining),
                 dict(operation='done', remaining_budget_before=remaining, remaining_budget_after=remaining)]
    trace = dict(protocol=gate.PROTOCOL, instance_id=key, mode='exam', task=spec['task'], action_spec=ACTION.as_dict(),
                 camera_spec=CAMERA, external_policy=policy, compatibility=dict(status='pass', reasons=[]),
                 wall_budget_ms=120000, max_ticks=N, max_attempts=1, rate_hz=20, lifecycle=lifecycle, ticks=ticks)
    cell = dict(trace=trace, initial_state_sha256=spec['initial_state_sha256'], delivery=proof)
    _, checked = parity.validate_cell(spec, digest(spec), cell, side)
    return cell, dict(key=key, side=side, front=front, wall=wall, ns=ledger, delivery=proof, checked=checked)
