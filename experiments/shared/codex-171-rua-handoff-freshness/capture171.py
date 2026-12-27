"""Capture the common tick-220 observation. Stop at the verified normal hand-back."""
import argparse
import os
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_rua_rebuild as source
from vla_diag_rua_rebuild import encode, live, need, room, sensor, sha, skill
from physics135 import command_hash, pc

VERSION = 'rua-before-release-v1'


def spec(group):
    need(type(group) is int and group in range(20), 'bad group')
    jobs, leaves = source.reference()
    i = group*4
    j = jobs[i]
    prefix = j['prefixes']['220']
    for n in range(i,i+4):
        job, leaf = jobs[n], leaves[n]
        source.runner.verify(job,leaf['physical'])
        need(job['init'] == group//4 and job['route'] == source.runner.GOALS[group%4] and
             job['fault'] is (n%4 >= 2) and job['prefixes']['220'] == prefix and
             job['tools'] == j['tools'] and leaf['views'][2] == leaves[n-n%2]['views'][2],
             'future suffix or intervention changes the shared prefix')
    return dict(protocol=VERSION, group=group, source=source.LEDGER, prefix=prefix,
                jobs=[r['key'] for r in jobs[i:i+4]], normal=j['prefixes']['240'],
                current=leaves[i]['views'][2], cameras=list(sensor.CAMERAS))


def check(group, doc, pixels=None):
    need(set(doc) == {'spec','earlier'} and encode(doc['spec']) == encode(spec(group)), 'wrong release pair')
    view = doc['earlier']
    need(set(view) == {'tick','rgb','opening'} and type(view['tick']) is int and view['tick']==220 and
         type(view['opening']) is float and 0 <= view['opening'] <= 1 and type(view['rgb']) is list and
         len(view['rgb']) == 2 and all(re.fullmatch('[0-9a-f]{64}',h) for h in view['rgb']), 'unexpected view')
    if pixels is not None:
        source.check_rgb(pixels,view['rgb'])
    return sha(encode(doc))


def measure(group, env, renderer, tape, folder):
    states, commands, views = [], [], []
    expected = spec(group)
    def state():
        return sha(np.asarray(env.get_sim_state(), dtype='<f8').tobytes())
    for tick, requested in enumerate(tape[:240], 1):
        command = live.actuate(requested, tick, False)
        commands.append(command.copy())
        obs,_,_,_ = env.env.step(command.copy())
        pc.check_sim_healthy(env)
        states.append(state())
        if tick not in (220,240):
            continue
        at = expected['prefix' if tick == 220 else 'normal']
        need(at == [command_hash(commands),sha(encode(states))], 'physical prefix mismatch')
        fingers = obs['robot0_gripper_qpos']
        opening = float(np.clip((fingers[0]-fingers[1])/.08,0.,1.))
        rgb = np.stack([sensor.observe(env,c,renderer)['color'] for c in sensor.CAMERAS])
        need(rgb.dtype == np.uint8 and rgb.shape == (2,256,256,3) and states[-1] == state(),
             'capture changed simulator state or image format')
        views.append(dict(rgb=live.rgb_pins(rgb), opening=opening))
        if tick == 220:
            with (folder/'220.rgb').open('xb') as stream:
                stream.write(rgb.tobytes())
    need(encode(views[1]) == encode(expected['current']), 'current observations not reproduced')
    return dict(spec=expected, earlier=dict(tick=220, **views[0]))


def execute(root, bank, group, pilot):
    need(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'CPU only')
    skill.verify_files(True)
    packet = spec(group)
    if group == 0:
        need(pilot is None, 'unexpected pilot')
        root.mkdir()
    else:
        need(check(0, skill.read(root/'0'/'receipt.json'), (root/'0'/'220.rgb').read_bytes()) == pilot,
             'unverified pilot')
    folder = root/str(group)
    folder.mkdir()
    skill.save(folder/'lock.json', packet)
    need(skill.configure(folder) == skill.prior()['stack'], 'different simulation stack')
    sensor.software_device()
    tapes = []
    for n in range(4):
        i = 4*group + n
        need(source.digest(bank,i) == sha(encode(source.reference()[1][i])), 'unverified source')
        path = bank/f'tree{group}'/packet['jobs'][n]/'requests.npy'
        need(path.resolve(strict=True) == path, 'unexpected tape path')
        tape = np.load(path,allow_pickle=False)
        need(tape.shape == (280,7) and tape.dtype == np.float32 and np.isfinite(tape).all() and
             np.abs(tape).max() <= 1 and command_hash(tape) ==
             source.reference()[1][i]['physical']['common']['requested'], 'wrong command tape')
        tapes.append(tape)
    # After tick 220 the two feedback controllers may issue different motions.
    need(len({t[:220].tobytes() for t in tapes}) == 1 and
         command_hash(tapes[0][:220]) == packet['prefix'][0], 'different pre-release commands')
    for i in (0,2):
        need(tapes[i][:240].tobytes() == tapes[i+1][:240].tobytes(), 'future choice affects hand-back')
    job = source.reference()[0][group*4]
    case = skill.trial(job['init'], job['route'])
    skill.admission.task_file(case.scene,case.init,case.goal,folder)
    env = pc.smoke.handover_from(case,folder,None,room.PROOF)
    try:
        import mujoco as mj
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        with mj.Renderer(model,height=256,width=256) as renderer:
            doc = measure(group,env,renderer,tapes[0],folder)
    finally:
        env.close()
    pin = check(group, doc, (folder/'220.rgb').read_bytes())
    skill.save(folder/'receipt.json',doc)
    print('verified',group,pin,flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--bank',type=Path,required=True)
    parser.add_argument('--group',type=int,choices=range(20),required=True)
    parser.add_argument('--pilot')
    args = parser.parse_args()
    execute(args.root.resolve(), args.bank.resolve(strict=True), args.group, args.pilot)
