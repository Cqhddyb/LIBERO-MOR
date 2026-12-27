"""AT09e. Live, four-decision, frozen-tool agent. Lockstep, not native ASPIRE."""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import numpy as np

import agent_protocol as wire
import agent_session as session
from bank_audit import HERE, bank, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import pose_controls as pc
import visual_controls as visual
import vla_diag_atlas_rgbd as sensor
from vla_diag_atlas_metrics import clock_report

PROTOCOL = 'AT09e-pick-update-release-declare-v1'
JAW = '8ac8da9c63c80cd0e9451475ad6a5aa15381a11508d6b880a4375cae80c309fa'
PROMPTS = 'df8985e00d27d3a9afa31def7335f49933ad7baa8b1d2b239da02fd736242494'
TICKS = (0, 140, 240, 280)


@dataclass(frozen=True)
class Case:
    init: int
    item: int
    switch: bool
    fault: bool

    @property
    def initial(self):
        return (self.init + self.item) % 2

    @property
    def order(self):
        return wire.ORDERS[2*self.item + self.initial]

    @property
    def goal(self):
        return 'ab'[self.item] + 'pr'[self.initial ^ self.switch]

    @property
    def trial(self):
        return pc.request(self.init, self.goal)

    @property
    def key(self):
        # No run IDs, paths, report names or sharding in this identity.
        base = self.trial.key(policy=wire.PIN, adapter=pc.VERSION, budget=pc.N, reset_seed=0)
        return sha(encode([base, JAW, PROMPTS, self.order, wire.UPDATES[self.switch], TICKS,
                           'hold-closed-221-240' if self.fault else 'normal']))

    def meta(self, history, opening):
        return dict(stage=len(history), instruction=self.order, history=history, opening=opening,
                    update=wire.UPDATES[self.switch] if history else None)


PLAN = [Case(1, i, change, fault) for i in (0, 1) for change in (False, True) for fault in (False, True)]


def source_pins():
    raw = (HERE/'jaw_controls.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw) == JAW and wire.instructions_pin() == PROMPTS, 'tool or prompt drift')
    doc = json.loads(raw)
    need(doc['privileged'] is False and doc['summary']['all']['discriminating'] == 10, 'tool not ready')
    return {r['init']: r['corrected_pin'] for r in doc['estimates']}


def programs(path, pin):
    prediction = json.loads(path.read_bytes())
    need(sha(encode(prediction)) == pin, 'tool prediction drift')
    plans = {(x, y): visual.targets(prediction, 'ab'[i]+'pr'[j])
             for i, x in enumerate(wire.OPTIONS[0]) for j, y in enumerate(wire.OPTIONS[1])}
    for x in wire.OPTIONS[0]:
        need(plans[x, 'PLATE'][:7] == plans[x, 'BASKET'][:7], 'destination leakage')
    return plans


def segment(plans, history, pose, actual_grip):
    """No access to the evaluator's goal, trigger, contact, score or future decisions."""
    n = len(history)
    need(1 <= n <= 3 and actual_grip in (-1, 1), 'invalid control context')
    opening = int(actual_grip == -1)
    if 'INVALID' in history:
        return [pose + [opening]] * (7, 5, 2)[n-1]
    if n == 1:
        return plans[history[0], 'PLATE'][:7]  # identical pick prefix for either destination
    route = plans[history[0], history[1]]
    if n == 2:
        return route[7:12]
    if history[2] == 'RETRY':
        return [route[11], route[12]]  # 20 ticks stationary opening, 20 ticks retreat
    need(history[2] == 'RETRACT', 'unknown recovery command')
    return [p[:7] + [opening] for p in route[12:]]


def actuate(requested, tick, enabled):
    value = requested.copy()
    if enabled and 221 <= tick <= 240:
        need(value[-1] == -1, 'no open command to interrupt')
        value[-1] = 1
    return value


async def execute(api, targets, start, receipts):
    keys = ['exam/frame', 'exam/step_budget', 'view/arms', 'exam/simulation_time_s']
    for target in targets:
        before, ref = (await api.read(keys, capture_ref=True)).result
        need(before['exam/frame'] == start, 'stale control')
        call = await api.action(groups={'right_ee': {'action_type': 'pose', 'values': target}},
                                decision_basis={'ref': ref, 'source': 'explicit'}, steps=20)
        record = call.result.copy()
        after = (await api.read(keys, ref=record.pop('observation_ref'))).result
        status = (await api.request.status(call.id)).result
        end = start + 20
        need(status == dict(request_id=call.id, status='completed', receipt=record)
             and record['execution_state'] == 'executed' and record['executed_steps'] == 20
             and record['decision_frame'] == record['start_frame'] == start
             and record['end_frame'] == after['exam/frame'] == end and after['exam/simulation_time_s'] == end/20
             and record['budget_before'] == before['exam/step_budget']
             and record['budget_after'] == after['exam/step_budget']
             and after['exam/step_budget']['remaining'] == pc.N-end, 'action receipt mismatch')
        receipts.append([start, 20, end, pc.N-end])
        start = end


def rgb_pins(pair):
    return [sha(im.tobytes()) for im in pair]


async def interact(case, api, env, renderer, rec, plans, agent, folder):
    history, decisions, receipts, packets = [], [], [], []
    for stage, tick in enumerate(TICKS):
        begin = time.perf_counter_ns()
        obs = (await api.read(['exam/frame', 'view/arms'])).result
        need(obs['exam/frame'] == tick, 'wrong decision time')
        arm = obs['view/arms']['robot']['right']
        rgb = np.stack([sensor.observe(env, cam, renderer)['color'] for cam in sensor.CAMERAS])
        packet = wire.pack(case.meta(history, arm['gripper']), rgb)
        record = agent.decide(stage, packet, rec.clock)
        decisions.append(dict(**record, opening=arm['gripper'], rgb=rgb_pins(rgb)))
        history.append(record['reply']['choice'])
        if stage == 3:
            if history[-1] == 'DONE':
                await api.done()
            elif history[-1] == 'FAILED':
                await api.give_up()
            post_ns = time.perf_counter_ns() - begin
        packets.append(packet)
        if stage < 3:
            targets = segment(plans, history, arm['pose'], rec.gripper[-1] if rec.gripper else -1)
            await execute(api, targets, tick, receipts)
    # Private packet used only by the independent no-render, no-model replay. Do not time disk writes.
    for stage, packet in enumerate(packets):
        with (folder/f'query-{stage}.bin').open('xb') as f:
            f.write(packet)
    return dict(decisions=decisions, receipts=receipts, post_ns=post_ns)


def check_packet(case, folder, online, tick, obs):
    """Bind each private RGB pair to the exact history and independently measured opening."""
    stage = TICKS.index(tick)
    record = online['decisions'][stage]
    history = [r['reply']['choice'] for r in online['decisions'][:stage]]
    fingers = obs['robot0_gripper_qpos']
    opening = float(np.clip((fingers[0]-fingers[1])/.08, 0., 1.))
    packet = (folder/f'query-{stage}.bin').read_bytes()
    _, _, rgb = wire.unpack(packet)
    need(sha(packet) == record['reply']['query'] and opening == record['opening']
         and rgb_pins(rgb) == record['rgb'] and packet == wire.pack(case.meta(history, opening), rgb),
         'observation, history or request mismatch')


def episode(case, folder, env, *, agent=None, plans=None):
    live = agent is not None
    t = case.trial
    target, _ = map(bank.inst, t.scene.assignments(t.goal)[0])
    states, commands, requests, codes = [], [], [], []
    if live:
        import mujoco as mj
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        renderer = mj.Renderer(model, height=256, width=256)
    else:
        online = json.loads((folder/'online.json').read_bytes())
        requested, executed = (np.load(folder/f'{x}.npy', allow_pickle=False) for x in ('requested', 'actions'))
        need(requested.shape == executed.shape == (pc.N, 7) and requested.dtype == executed.dtype == np.float32,
             'partial replay')
    initial = env.env._get_observations()
    rec = pc.TransferRecorder(env, t.scene_id, t.goal, pc.N)

    def step(u):
        tick = len(states) + 1
        need(u.shape == (7,) and u.dtype == np.float32 and np.isfinite(u).all() and abs(u).max() <= 1, 'control')
        requests.append(u.copy())
        # Suppress the fault for an invalid pick/route: a hold is not an attempted release.
        if tick == 221:
            attempted = requests[-2][-1] == 1 and u[-1] == -1
            step.interrupt = case.fault and attempted
        value = actuate(u, tick, step.interrupt)
        if not live:
            need(np.array_equal(value, executed[tick-1]), 'actuation mismatch')
            value = executed[tick-1]
        commands.append(value.copy())
        raw, _, _, _ = env.env.step(value.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(), dtype='<f8').tobytes()))
        rec.tick(value[-1])
        if tick > pc.N-10:
            codes.append(pc.atom_codes(env, rec, t.scene))
        return raw

    step.interrupt = False
    if live:
        try:
            api = pc.Exam(case.order, initial, step, budget=pc.N, rgb=False)
            online = asyncio.run(interact(case, api, env, renderer, rec, plans, agent, folder))
        finally:
            renderer.close()
    else:
        check_packet(case, folder, online, 0, initial)
        for tick, cmd in enumerate(requested, 1):
            raw = step(cmd)
            if tick in TICKS:
                check_packet(case, folder, online, tick, raw)
    need(len(states) == pc.N, 'incomplete trajectory')
    actions, asked = [np.asarray(x, dtype='<f4') for x in (commands, requests)]
    proc = rec.finish()
    clock = proc.pop('clock')
    if live:
        need(clock == clock_report(rec.clock.fields(), pc.N, proc['terminal']['strict_first']), 'clock mismatch')
        online['clock'] = clock
        save(folder/'clock.json', rec.clock.fields())
        save(folder/'online.json', online)
        for name, array in (('actions', actions), ('requested', asked)):
            with (folder/f'{name}.npy').open('xb') as f:
                np.save(f, array, allow_pickle=False)
    else:
        fields = json.loads((folder/'clock.json').read_bytes())
        need(clock_report(fields, pc.N, proc['terminal']['strict_first']) == online['clock'], 'clock replay')
    changed = np.nonzero(np.any(actions != asked, axis=1))[0] + 1
    physical = dict(process=proc, endpoint=pc.terminal_readout(codes, None),
                    motion=pc.motion([p[:3] for p in rec.poses[target]], rec.fingers, target),
                    commands=sha(actions.tobytes()), states=sha(encode(states)), requested=sha(asked.tobytes()),
                    changed=changed.tolist(), target_mask=rec.fingers[239].get(target, 0),
                    held=sorted(k for k, mask in rec.fingers[239].items() if mask == 3),
                    grip_blocks=[int(actions[k, -1]) for k in range(19, pc.N, 20)],
                    prefixes={str(k): [sha(actions[:k].tobytes()), sha(encode(states[:k]))] for k in (140, 220, 240)})
    return physical, online


def words(row):
    return [x['reply']['choice'] for x in row['online']['decisions']]


def check_case(case, row, seen, views):
    need(set(row) == {'key', 'init', 'goal', 'switch', 'fault', 'physical', 'online', 'replay'}
         and row['key'] == case.key and row['init'] == case.init and row['goal'] == case.goal
         and row['switch'] is case.switch and row['fault'] is case.fault, 'case identity')
    p, o = row['physical'], row['online']
    need(set(p) == {'process', 'endpoint', 'motion', 'commands', 'states', 'requested', 'changed',
                    'target_mask', 'held', 'grip_blocks', 'prefixes'} and row['replay'] == sha(encode(p)),
         'physical or replay drift')
    need(set(o) == {'decisions', 'receipts', 'post_ns', 'clock'} and len(o['decisions']) == 4, 'missing stage')
    need(set(p['prefixes']) == {'140', '220', '240'} and all(len(x) == 2 and all(
        re.fullmatch('[0-9a-f]{64}', s) for s in x) for x in p['prefixes'].values()), 'prefix hashes')
    core = {k: p[k] for k in ('process', 'endpoint', 'motion', 'commands', 'states')}
    core['prefix'] = p['prefixes']['140']
    pc.check_row(case.init, case.goal, dict(key=case.key, init=case.init, goal=case.goal, receipts=o['receipts'],
                 physical=core, replay=sha(encode(core))), lambda t: case.key)
    for k, decision in enumerate(o['decisions']):
        session.check_decision(k, decision, seen)
    need(o['decisions'][0]['rgb'] == [views[case.init]['views'][k]['fields']['color'] for k in sensor.CAMERAS],
         'wrong initial rendering')
    d = words(row)
    attempted = 'INVALID' not in d[:2]
    fired = case.fault and attempted
    expected = list(range(221, 241)) if fired else []
    need(p['changed'] == expected and re.fullmatch('[0-9a-f]{64}', p['requested'])
         and (p['requested'] != p['commands']) == fired, 'incorrect injection')
    target = bank.inst(case.trial.scene.assignments(case.goal)[0][0])
    need(p['target_mask'] in (0, 1, 2, 3) and sorted(set(p['held'])) == p['held']
         and set(p['held']) <= set(map(bank.inst, case.trial.scene.objects))
         and (p['target_mask'] == 3) == (target in p['held']), 'contact audit')
    grip = -1 if d[0] == 'INVALID' else 1
    after = grip if not attempted or fired else -1
    last = -1 if d[2] == 'RETRY' and attempted else after
    need(p['grip_blocks'] == [-1]*4 + [grip]*7 + [after] + [last]*2, 'unexpected gripper behavior')
    full = o['clock']['full']
    waits = [x['wait_ns'] for x in o['decisions'][:3] if not x['reused']]
    need(full['ticks'] == pc.N and abs(full['sim_s']-14.) < 1e-6 and full['complete_calls'] == len(waits)
         and full['request_union_s'] == full['request_sum_s'] == full['blocked_s'] == sum(waits)/1e9
         and full['wall_s'] > full['blocked_s'] and full['wall_minus_sim_s'] == full['wall_s']-full['sim_s']
         and full['inflight_calls'] == 0 and type(o['post_ns']) is int
         and o['post_ns'] > o['decisions'][3]['wait_ns'], 'clock fields')


def count(rows):
    """Keep opportunities, actions and physical effects separate, including invalid decisions."""
    result = {}
    for r in rows:
        pick, place, recovery, label = words(r)
        p = r['physical']
        term = p['process']['terminal']
        g = r['goal']
        strict, done = term['strict'], label == 'DONE'
        retry = recovery == 'RETRY'
        held = p['target_mask'] == 3
        fired = bool(p['changed'])
        ok_pick = pick == wire.OPTIONS[0]['ab'.index(g[0])]
        ok_place = place == wire.OPTIONS[1]['pr'.index(g[1])]
        bits = dict(n=True, correct_pick=ok_pick, correct_destination=ok_place, both_correct=ok_pick and ok_place,
                    attempted='INVALID' not in (pick, place), injected=fired, target_held=held,
                    injected_and_target_held=fired and held, retry=retry, retract=recovery == 'RETRACT',
                    retry_if_injected_held=fired and held and retry,
                    retry_strict_if_injected_held=fired and held and retry and strict,
                    retry_without_bilateral=retry and not p['held'], strict=strict, done=done,
                    strict20_defined=term['strict20'] is not None, strict20=term['strict20'] is True,
                    tolerant=p['process']['quality']['tolerant'], supported=p['endpoint']['supported'][g],
                    done_strict=done and strict, false_done=done and not strict,
                    missed_done=label == 'FAILED' and strict, correct_failed=label == 'FAILED' and not strict,
                    invalid_declaration=label == 'INVALID', other_run3=term['other_run3'])
        for key, flag in bits.items():
            result[key] = result.get(key, 0) + int(bool(flag))
    return result


def paired(rows, offset, tick):
    pairs = [(rows[i], rows[i+offset]) for i in range(len(rows)) if not i & offset]
    matches = response = changed_choice = 0
    for a, b in pairs:
        k = 1 if tick == 140 else 2
        same = a['physical']['prefixes'][str(tick)] == b['physical']['prefixes'][str(tick)]
        da, db = (r['online']['decisions'] for r in (a, b))
        same &= all(x['reply']['query'] == y['reply']['query'] for x, y in zip(da[:k], db[:k], strict=True))
        if tick == 140:
            same &= da[k]['rgb'] == db[k]['rgb'] and da[k]['opening'] == db[k]['opening']
        matches += same
        x, y = words(a)[k], words(b)[k]
        changed_choice += same and x != y and 'INVALID' not in (x, y)
        if tick == 140:
            response += same and count([a, b])['correct_destination'] == 2
        else:
            response += (same and not a['physical']['held'] and b['physical']['target_mask'] == 3
                         and bool(b['physical']['changed']) and (x, y) == ('RETRACT', 'RETRY'))
    return dict(pairs=len(pairs), matched=matches, changed_choice=changed_choice, appropriate_both=response)


def receipt_sum(values):
    """Reproduce original ordered addition even on Python 3.12+ (compensated sum)."""
    total = 0
    for item in values:
        total += item
    return total


def report(rows, gate_path, *, plan=PLAN, protocol=PROTOCOL):
    info, gate_pin = session.gate(gate_path)
    pins = source_pins()
    views = visual.load_receipt()
    need(len(rows) == len(plan) and len({r['key'] for r in rows}) == len(rows), 'incomplete or repeated cases')
    seen = {}
    for case, row in zip(plan, rows, strict=True):
        check_case(case, row, seen, views)
    groups = dict(all=count(rows))
    for name, flag in (('fault', 'fault'), ('normal', 'fault'), ('switch', 'switch'), ('keep', 'switch')):
        groups[name] = count([r for r in rows if r[flag] == (name == flag)])
    decisions = [r['online']['decisions'] for r in rows]
    stages = []
    for k in range(4):
        new = [ds[k]['reply'] for ds in decisions if not ds[k]['reused']]
        stages.append(dict(tick=TICKS[k], calls=len(new), reused=len(rows)-len(new),
                           tokens=sum(r['tokens'] for r in new), inference_ms=receipt_sum(r['ms'] for r in new),
                           invalid_calls=sum(r['choice'] == 'INVALID' for r in new)))
    clocks = {key: receipt_sum(r['online']['clock']['full'][key] for r in rows)
              for key in ('wall_s', 'sim_s', 'blocked_s', 'wall_minus_sim_s')}
    clocks.update(post_s=sum(r['online']['post_ns'] for r in rows)/1e9,
                  declaration_wait_s=sum(ds[3]['wait_ns'] for ds in decisions)/1e9)
    forks = dict(update=paired(rows, 2, 140), release=paired(rows, 1, 220))
    summary = dict(groups=groups, forks=forks, stages=stages, fresh_calls=len(seen), reused=4*len(rows)-len(seen),
                   clock=clocks, cpu_replays=len(rows), action_receipts=sum(len(r['online']['receipts']) for r in rows),
                   prefix_gate=all(p['matched'] == p['pairs'] for p in forks.values()))
    return dict(protocol=protocol, worker=info, synthetic_gate=gate_pin, visual_tool=JAW,
                profile='frozen-table-skills-llvmpipe-lockstep', predictions={str(c.init):pins[c.init] for c in plan},
                rows=rows, summary=summary)


def run_one(root, index, *, agent=None, plans=None, plan=PLAN, protocol=PROTOCOL, runner=__file__):
    case = plan[index]
    folder = root/case.key
    live = agent is not None
    if live:
        folder.mkdir()
        save(folder/'lock.json', dict(key=case.key, index=index, protocol=protocol))
        with (folder/'episode.bddl').open('xb') as f:
            f.write(case.trial.scene.compile(case.init, case.goal)[1].encode())
    else:
        need(not (folder/'replay.json').exists(), 'duplicate replay')
    env = pc.smoke.handover(case.trial, folder, None)
    try:
        data, online = episode(case, folder, env, agent=agent, plans=plans)
    finally:
        env.close()
    if not live:
        need(encode(data) == (folder/'primary.json').read_bytes().rstrip(), 'physical replay mismatch')
        save(folder/'replay.json', sha(encode(data)))
        return
    save(folder/'primary.json', data)
    subprocess.run([sys.executable, str(Path(runner).resolve()), '--replay', str(root), '--index', str(index)],
                   check=True, timeout=150)
    replay = json.loads((folder/'replay.json').read_bytes())
    need(replay == sha(encode(data)), 'bad replay receipt')
    row = dict(key=case.key, init=case.init, goal=case.goal, switch=case.switch, fault=case.fault,
               physical=data, online=online, replay=replay)
    save(folder/'receipt.json', row)
    print('VERIFIED', index, flush=True)
    return row


def run(args, *, plan=PLAN, protocol=PROTOCOL, runner=__file__, summarize=report):
    info, gate_pin = session.gate(args.gate)
    need(gate_pin == session.gate(HERE/'worker_check.json')[1], 'unregistered gate')
    pins = source_pins()
    plans = {i: programs(args.source/f'vision{i}.json', pins[i]) for i in sorted({c.init for c in plan})}
    ids = [c.key for c in plan]
    need(len(set(ids)) == len(ids), 'repeated request')
    root = args.run.resolve()
    root.mkdir(parents=True)
    need(configure(root) == prior()['stack'], 'simulator mismatch')
    sensor.software_device()
    save(root/'plan.json', dict(keys=ids, prompts=PROMPTS, gate=gate_pin, visual=JAW))
    with session.worker(args.worker, args.runtime, args.gpu, info) as call:
        agent = session.Decisions(call)
        rows = [run_one(root, k, agent=agent, plans=plans[c.init], plan=plan, protocol=protocol, runner=runner)
                for k, c in enumerate(plan)]
    doc = summarize(rows, args.gate)
    save(root/(Path(runner).stem+'.json'), doc)
    print('Complete audit', doc['summary']['cpu_replays'], doc['summary']['prefix_gate'])


def main(*, plan=PLAN, protocol=PROTOCOL, runner=__file__, summarize=report, description=__doc__):
    parser = argparse.ArgumentParser(description=description)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ('run', 'verify', 'replay'):
        mode.add_argument('--'+name, type=Path)
    for name in ('worker', 'runtime', 'source', 'gate'):
        parser.add_argument('--'+name, type=Path)
    parser.add_argument('--gpu', type=int)
    parser.add_argument('--index', type=int, choices=range(len(plan)))
    args = parser.parse_args()
    if args.verify:
        raw = args.verify.read_bytes().replace(b'\r\n', b'\n')
        doc = summarize(json.loads(raw)['rows'], HERE/'worker_check.json')
        need(encode(doc)+b'\n' == raw, 'summary drift')
        print(sha(raw), json.dumps(doc['summary'], indent=2))
    else:
        need(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'simulator must be CPU only')
        if args.replay:
            need(args.index is not None, 'missing replay slot')
            run_one(args.replay, args.index, plan=plan, protocol=protocol, runner=runner)
        else:
            need(all(x is not None for x in (args.source, args.worker, args.runtime, args.gate, args.gpu)), 'inputs')
            run(args, plan=plan, protocol=protocol, runner=runner, summarize=summarize)


if __name__ == '__main__':
    main()
