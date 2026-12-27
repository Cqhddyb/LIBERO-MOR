"""Qualify a new workspace without importing main-table state or changing the visual skill."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import vla_diag_atlas_admission as admission
from bank_audit import bank, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import jaw_controls as jaw
from jaw_controls import pc, v
from visual_controls import sensor

SCENE = bank.SCENES['living--chocolate_pudding--cream_cheese']
PROTOCOL = 'rua-living-fixed-skill-129-v1'
ASSETS = '60b83722610bdb991f6a361db0b804611f617543ccea456c4dd3f9224a9baf85'
GOALS = ('ap', 'ar', 'bp', 'br')


def raw(path):
    return path.read_bytes().replace(b'\r\n', b'\n')


def trial(i, g):
    need(type(i) is int and i in range(5) and g in GOALS, 'unregistered layout or goal')
    need(SCENE.objects[:4] == pc.smoke.SCENE.objects[:4] and
         SCENE.assignments(g) == pc.smoke.SCENE.assignments(g), 'vocabulary drift')
    return pc.smoke.Trial(SCENE.id, i, g)


def skill_key(t):
    need(t == trial(t.init, t.goal), 'wrong skill trial')
    return t.key(policy=jaw.PROTOCOL, adapter=v.TOOL_PIN, budget=pc.N, reset_seed=0)


def verify_files(physical=False):
    asset_list = raw(HERE.parent/'codex-110-atlas-four-workspaces/assets.json')
    need(sha(asset_list) == ASSETS and len(json.loads(asset_list)) == 124, 'inventory changed')
    need(sha(raw(v.TOOL)) == v.TOOL_PIN and pc.PREFIX == 140 and pc.N == 280, 'tool or budget drift')
    if physical:
        need(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'CPU only')
        root = (ROOT/'libero/libero/assets').resolve(strict=True)
        for name, pin in json.loads(asset_list).items():
            path = root/name
            need(path.resolve(strict=True) == path and path.is_relative_to(root) and
                 sha(path.read_bytes()) == pin, 'incorrect assets: '+name)


def cpu_proof(cpu):
    need(len(cpu) == 5, 'missing layouts')
    for i, pair in enumerate(cpu):
        need(not admission.cpu_reasons(SCENE, i, pair), 'unsafe handover')
    return dict(scene_id=SCENE.id, cpu=cpu, summary=dict(matched=5))


def capture(folder, t, proof, *, store):
    import mujoco as mj
    folder.mkdir()
    admission.task_file(t.scene, t.init, t.goal, folder)
    env = pc.smoke.handover_from(t, folder, None, proof)
    try:
        def state():
            return sha(np.asarray(env.get_sim_state(), dtype='<f8').tobytes())
        pin = proof['cpu'][t.init][0]['end']
        need(state() == pin, 'wrong physical start')
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        views = {}
        with mj.Renderer(model, height=256, width=256) as renderer:
            for name in sensor.CAMERAS:
                first = sensor.observe(env, name, renderer)
                second = sensor.observe(env, name, renderer)
                need(state() == pin and all(np.array_equal(first[k], second[k]) for k in sensor.FIELDS),
                     'capture drift')
                views[name] = sensor.measure(first)
                if store:
                    with (folder/(name+'.npz')).open('xb') as f:
                        np.savez(f, **first)
        need(state() == pin, 'render changed physical state')
        return views
    finally:
        env.close()


def locate(root, i, proof, axis):
    folder = root/str(i)
    views = capture(folder, trial(i, 'ap'), proof, store=True)
    other = capture(folder/'other', trial(i, 'br'), proof, store=False)
    need(views == other, 'goal affected sensor')
    packet = v.payload(root, dict(init=i, views=views))
    save(folder/'tool-lock.json', dict(init=i, views=views))
    before = time.monotonic_ns()
    p = v.infer(packet)
    elapsed = time.monotonic_ns()-before
    original = sha(encode(p))
    if 'locations' in p:
        name = sensor.CAMERAS[1]
        with np.load(folder/(name+'.npz'), allow_pickle=False) as f:
            arm = f['eef_xyzw']
        need(sha(arm.tobytes()) == views[name]['fields']['eef_xyzw'], 'unbound wrist')
        p['locations']['orientation'] = jaw.orientation(axis, arm[3:])
        v.validate(p)
        for g in GOALS:
            need(np.asarray(v.targets(p, g)).shape == (14, 8), 'unusable skill')
    save(root/f'vision{i}.json', p)
    row = dict(init=i, views=views, other_pin=sha(encode(other)), original=original,
               corrected=sha(encode(p)), missing=p.get('missing'), tool_ns=elapsed)
    save(folder/'measurement.json', row)
    return row


def report(cpu, estimates):
    verify_files()
    doc = cpu_proof(cpu)
    need(len(estimates) == 5, 'incomplete gate')
    front = set()
    available = []
    for i, e in enumerate(estimates):
        views = e['views']
        need(set(e) == {'init','views','other_pin','original','corrected','missing','tool_ns'} and
             e['init'] == i and set(views) == set(sensor.CAMERAS) and e['other_pin'] == sha(encode(views)) and
             type(e['tool_ns']) is int and e['tool_ns'] > 0, 'unpaired measurement')
        for view in views.values():
            need(set(view) == {'fields','roundtrip_px','valid_depth'} and 0 <= view['roundtrip_px'] < 1e-5 and
                 view['valid_depth'] == 65536 and set(view['fields']) == set(sensor.FIELDS) and
                 all(re.fullmatch('[0-9a-f]{64}', s) for s in view['fields'].values()), 'unverified camera')
        a,b = [views[n]['fields'] for n in sensor.CAMERAS]
        need(a['T'] != b['T'] and all(a[n] == b[n] for n in ('eef_xyzw', 'fingers')), 'mismatched views')
        front.add(a['color'])
        need(all(re.fullmatch('[0-9a-f]{64}', e[k]) for k in ('original','corrected')), 'bad tool pin')
        if e['missing'] is None:
            need(e['original'] != e['corrected'], 'jaw transform absent')
            available.append(i)
        else:
            v.validate(dict(missing=e['missing']))
            need(e['original'] == e['corrected'] == sha(encode(dict(missing=e['missing']))), 'missing drift')
    keys = [skill_key(trial(i,g)) for i,g in pc.PLAN]
    need(len(front) == 5 and len(set(keys)) == len(keys) == 20, 'duplicate layout or control')
    doc.update(protocol=PROTOCOL, assets=ASSETS, robot=jaw.XML, tool=v.TOOL_PIN,
               profile=jaw.PROTOCOL, estimates=estimates, keys=keys)
    doc['summary'].update(available=available, registered=20, dispatchable=4*len(available),
                          tool_calls=5, agent_calls=0, control_ticks=0)
    return doc


def read(path, pin=None):
    data = raw(path)
    need(pin is None or pin == sha(data), 'receipt pin mismatch')
    obj = json.loads(data)
    need(encode(obj)+b'\n' == data, 'noncanonical receipt')
    return obj


def checked(path, pin=None):
    doc = read(path, pin)
    need(encode(doc) == encode(report(doc['cpu'], doc['estimates'])), 'gate drift')
    return doc


def run(root):
    verify_files(True)
    root.mkdir(parents=True)
    need(configure(root) == prior()['stack'], 'simulator stack changed')
    sensor.software_device()
    axis = jaw.verify_robot()
    cpu = [admission.measure_cpu(SCENE, i, root/'cpu'/str(i)) for i in range(5)]
    save(root/'cpu.json', cpu)
    proof = cpu_proof(cpu)
    estimates = [locate(root, i, proof, axis) for i in range(5)]
    save(root/'gate.json', report(cpu, estimates))
    return checked(root/'gate.json')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run', type=Path)
    mode.add_argument('--verify', type=Path)
    args = ap.parse_args()
    doc = run(args.run.resolve()) if args.run else checked(args.verify)
    print(doc['summary'])
