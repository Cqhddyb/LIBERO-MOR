"""Trusted native-policy host for Atlas lift quartets. No scripts or privileged prefixes.

A policy speaks the existing vla_diag_worker wire. The organizer owns the pipe,
permanent store and independent replay. H is a *query* interval, not a tick budget.
"""
from pathlib import Path
import json
from time import perf_counter_ns as clock

import vla_diag_rua_lift_runtime as rt
from vla_diag_rua_lift import task, host_pin, view, need, sha, digest, save, read

T = task.TICKS
# Replay evidence has the same resolution for every policy, independent of its H.
STRIDE = 10
RESET = b'{"op":"reset"}\n'
VIEWS = ('agentview_image', 'robot0_eye_in_hand_image')
PROP = ('robot0_eef_pos', 'robot0_eef_quat', 'robot0_gripper_qpos')


def schedule(h):
    need(type(h) is int and 1 <= h <= 220, 'bad replan interval')
    return [(i, min(h, T-i)) for i in range(0, T, h)]


def packet(raw, text, capture):
    import numpy as np
    from vla_diag import encode, EXT, WRIST, PROP as fields
    need((EXT, WRIST) == VIEWS and tuple(fields) == PROP and type(text) is str and text, 'bad input profile')
    obs = {k: raw[k] for k in PROP}
    obs['instruction'] = text
    for key, name in zip(VIEWS, view.CAMERAS, strict=True):
        rgb = capture(name)
        need(rgb.shape == (256, 256, 3) and rgb.dtype == np.uint8, 'bad image')
        # GLFW Renderer returns top row first; robosuite 1.4.1 opengl returns bottom first.
        # Restore the old *wire* rows once. Native checkpoint processors still own their flips.
        obs[key] = np.ascontiguousarray(rgb[::-1])
    return encode(obs, dict(uses_language=True, uses_proprio=True, rgb_views=list(VIEWS)))


def validate_packet(blob, text, screen=None):
    import math
    header, frames = blob.split(b'\n', 1)
    doc = json.loads(header)
    need(json.dumps(doc, allow_nan=False).encode() == header and set(doc) == {'op','state','views'} and
         doc['op'] == 'predict' and doc['views'] == list(VIEWS) and len(frames) == 2*256*768, 'wire framing')
    state = doc['state']
    need(set(state) == {*PROP,'instruction'} and state['instruction'] == text, 'unexpected state or text')
    for name, count in zip(PROP, (3,4,2), strict=True):
        a = state[name]
        need(isinstance(a,list) and len(a) == count and all(type(x) in (int,float) and math.isfinite(x) for x in a),
             'wrong proprioception')
    if screen is not None:
        for k, name in enumerate(view.CAMERAS):
            first = 256*k
            restored = b''.join(frames[i*768:(i+1)*768] for i in range(first+255,first-1,-1))
            need(sha(restored) == screen['rgb'][name], 'first frame lost, rotated or not converted')


def decode(blob, h):
    import numpy as np
    import math
    data = json.loads(blob)
    need(blob == json.dumps(data, allow_nan=False).encode()+b'\n' and set(data) == {'chunk','ms'} and
         type(data['ms']) in (float,int) and math.isfinite(data['ms']) and data['ms'] > 0, 'malformed reply')
    x = np.asarray(data['chunk'])
    need(x.shape == (h,7) and x.dtype.kind in 'fiu' and np.isfinite(x).all() and abs(x).max() <= 1,
         'invalid native proposal')
    return x.astype('<f4'), round(1e6*data['ms'])


def transport(blocks, applied, h):
    need(len(blocks) == len(schedule(h)) and all(len(b) == 28*h for b in blocks), 'incomplete blocks')
    raw = b''.join(blocks)
    need(len(applied) == T*28 and raw[:T*28] == applied, 'changed policy command')
    return dict(proposed=sha(raw), commands=sha(applied), discarded=len(raw)//28-T)


def control(folder, initial, text, step, camera, h, peer):
    """Private material is create-only. Include reset, capture, transport and logging in wall time."""
    def exchange(stem, blob):
        nonlocal wait
        rt.physical.put(folder/(stem+'.spent'), blob)
        t0 = clock()
        need(t0 < cutoff, 'late dispatch')
        peer.send_bytes(blob)
        need(peer.poll(max(0,(cutoff-clock())*1e-9)), 'late reply')
        reply = peer.recv_bytes(65536)
        t1 = clock()
        need(t0 < t1 < cutoff, 'deadline')
        wait += t1-t0
        rt.physical.put(folder/(stem+'.reply'), reply)
        return reply, (t0-start,t1-start)

    raw = initial
    wait = 0
    queries, ticks, blocks, applied = [], [], [], []
    start = clock()
    cutoff = start+task.WALL_NS
    ack, reset = exchange('reset', RESET)
    need(ack == b'{"reset": true}\n', 'episode reset refused')
    for i, n in schedule(h):
        begin = clock()-start
        blob = packet(raw, text, camera.capture)
        validate_packet(blob, text, None if i else camera.screen)
        reply, (sent, received) = exchange(f'q{i:03}', blob)
        block, model_ns = decode(reply, h)
        blocks.append(block.tobytes())
        queries.append(dict(t=i, used=n, packet=sha(blob), native=sha(block.tobytes()),
                            begin=begin, sent=sent, received=received, model_ns=model_ns))
        for a in block[:n]:
            need(clock() < cutoff, 'late command')
            applied.append(a.tobytes())
            raw = step(a.copy())
            ticks.append(clock()-start)
            need(ticks[-1] < task.WALL_NS, 'physical timeout')
    tape = b''.join(applied)
    return tape, dict(reset=list(reset), queries=queries, ticks=ticks, wait_ns=wait, wall_ns=ticks[-1],
                      **transport(blocks, tape, h))


def measure(folder, s, job, h, peer):
    import mujoco as mj
    with rt.scene(folder, s, job, False) as (m,start,initial,text), mj.Renderer(m.m,height=256,width=256) as r:
        camera = rt.Witness(rt.rt.Cameras(m,r,start),job,s['screen'])
        cap = rt.Capture(m,STRIDE)
        try:
            tape, stats = control(folder,initial,text,cap.step,camera,h,peer)
        finally:
            if camera.receipt is not None:
                save(folder/'first.json',camera.receipt)
        sim = round((float(m.d.time)-m.time)*1e6)
    need(tape == b''.join(cap.actions) and sim == 14_000_000 and stats['commands'] == cap.result()['commands'],
         'different physical tape or clock')
    rt.physical.put(folder/'applied.bin',tape)
    motion = dict(start=digest(start), key=job['key'], signals=cap.signals, sim_us=sim,
                  delivered=[b['applied'] for b in cap.blocks], **cap.result())
    return dict(motion=motion, blocks=cap.blocks, first=camera.receipt, stats=stats)


def token(u):
    return dict(commands=u['motion']['commands'], attested=digest([digest(u['motion']),u['blocks']]))


def inspect(folder, s, job, h):
    """Check raw private inputs, all returned blocks, delivered tape and replay before projection."""
    u = read(folder/'measured.json')
    replay = read(folder/'verified.json')
    stats = u['stats']
    text = task.generate(s['index'],job['role'])[0]['instruction']
    need(read(folder/'issued.spent') == job['key'] and sha((folder/'input.bddl').read_bytes()) == job['bddl'] and
         read(folder/'first.json') == u['first'] and read(folder/'replay.spent') == token(u) and
         (folder/'reset.spent').read_bytes() == RESET and (folder/'reset.reply').read_bytes() == b'{"reset": true}\n',
         'private binding')
    blocks = []
    for q, (i, n) in zip(stats['queries'],schedule(h),strict=True):
        blob = (folder/f'q{i:03}.spent').read_bytes()
        validate_packet(blob,text,None if i else s['screen'])
        block, worker = decode((folder/f'q{i:03}.reply').read_bytes(), h)
        blocks.append(block.tobytes())
        need(q['packet'] == sha(blob) and q['native'] == sha(blocks[-1]) and q['model_ns'] == worker and
             (q['t'],q['used']) == (i,n), 'changed private query')
    tape = (folder/'applied.bin').read_bytes()
    tx = transport(blocks,tape,h)
    need(all(stats[k] == v for k,v in tx.items()) and tx['commands'] == u['motion']['commands'] and
         [sha(tape[t*28:(t+STRIDE)*28]) for t in range(0,T,STRIDE)] == u['motion']['delivered'] ==
         [b['applied'] for b in u['blocks']] and replay['attested'] == token(u)['attested'] and
         replay['replayed'] == digest(u['motion']), 'tape or replay drift')
    return dict(motion=u['motion'], blocks=digest(u['blocks']), first=u['first'], stats=stats, replay=replay)
