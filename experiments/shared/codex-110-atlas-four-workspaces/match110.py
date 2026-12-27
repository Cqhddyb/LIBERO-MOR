"""Check only the five outstanding living-room render bindings on a candidate device."""
import argparse
import os
from pathlib import Path

from resume110 import admission, configure, dispatch, encode, need, prior, read, save, sha, split, verify_assets


def requested():
    plan, proof = dispatch()
    want = split(plan, proof)['reference']
    return [(admission.bank.SCENES[j['scene']], j['init'], proof['rows'][j['slot']//4])
            for j in plan['jobs'] if j['slot'] in want and j['goal'] == 'ap']


def measure(root, gpu):
    requests = requested()
    need(len(requests) == 5 and verify_assets() == 124, 'different assets or schedule')
    if gpu is None:
        root.mkdir(parents=True)
        need(configure(root) == prior()['stack'], 'different physics')
        for i, (scene, init, target) in enumerate(requests):
            cpu = admission.measure_cpu(scene, init, root/'cpu'/str(i))
            save(root/f'{i}.json', cpu)
            need(encode(cpu) == encode(target['cpu']), 'different CPU result')
            print('CPU verified', i, flush=True)
    else:
        os.environ['LIBERO_CONFIG_PATH'] = str(root/'config')
        with admission.camera.exclusive_device(gpu) as egl:
            for i, (scene, init, target) in enumerate(requests):
                cpu = read(root/f'{i}.json')
                need(encode(cpu) == encode(target['cpu']), 'changed CPU result')
                gpu_pair = admission.measure_gpu(scene, init, root/'gpu'/str(i), egl)
                result = dict(start_id=scene.start(init)['start_id'], cpu=cpu, gpu=gpu_pair)
                save(root/f'{i}.proof.json', result)
                need(not admission.reasons(scene, init, result) and encode(result) == encode(target),
                     'different camera or physical start')
                print('EGL verified', i, sha(encode(result)), flush=True)
        save(root/'matched.json', [sha(encode(r)) for _, _, r in requests])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root', type=Path)
    ap.add_argument('--gpu', type=int)
    a = ap.parse_args()
    measure(a.root.resolve(), a.gpu)
