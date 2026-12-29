"""One gated visual reset per direction and a separate two-query synthetic policy check."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reset257 as cpu
from reset257 import HERE, digest, encode, gate, load, need, write
from vla_diag_atlas_device import exclusive_device

CPU = 'bccef754750777dc2a3f57299e59a3b6c264702053b2bb31d19878b305cab2c0'
ADAPTER = HERE.parent/'codex-030-benchmark-execution/smolvla_external.py'
ADAPTER_HASH = 'be7fa4ac8a4444800791a15b41d3e5d184e3a39673616dbb97cd94bb63b6f97a'
INTERFACE = dict(name='SmolVLA-LIBERO-external', horizon=10, wrist=True, uses_language=True,
                 uses_proprio=True, revision='9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8')
RESERVATION = dict(index=cpu.KIT, cpu=CPU, adapter=ADAPTER_HASH, reset_seed=60500, cameras=12,
                   synthetic_calls=2, real_policy_calls=0, mode='camera-then-synthetic-v1')


def locked(kit):
    roster = cpu.lock(kit)
    proof = cpu.recount(roster,load((HERE/'cpu.json').read_bytes()))
    need(proof['cpu_gate'] and proof['ledger'] == CPU and
         digest(ADAPTER.read_bytes().replace(b'\r\n',b'\n')) == ADAPTER_HASH, 'wrong CPU or adapter')
    return roster


def authorize(root, release):
    need(not root.exists() and not root.is_symlink(), 'existing attempt')
    grant = HERE/'camera-release.json'
    need(grant.is_file() and not grant.is_symlink() and grant.read_bytes() == encode(RESERVATION)+b'\n'
         and digest(encode(RESERVATION)) == release, 'no matching camera-only release')


def view_hash(frame):
    need(type(frame) is np.ndarray and frame.shape == (256,256,3) and frame.dtype == np.uint8
         and np.std(frame)>1, 'invalid raw RGB')
    return digest(frame.tobytes())


def visible(gpu, owners):
    # The renderer may not appear as a compute process. The model must appear after its first query.
    args = ['nvidia-smi','-i',str(gpu),'--query-compute-apps=pid','--format=csv,noheader,nounits']
    seen = {int(k) for k in subprocess.check_output(args, timeout=12).split()}
    need(seen <= ({os.getpid()} | owners) and owners <= seen, 'device ownership changed')


def visual_row(folder, i, record, egl):
    from auditable_verifier import make_deterministic_env
    import native_reset as reset
    task = record['task']
    path = folder/f'{i:04d}'/'episode.bddl'
    seed = task['seed']
    reset.seed(seed)
    env = make_deterministic_env(str(path),gpu_id=egl,use_camera=True)
    try:
        state = reset.observe(env, cpu.resolve(record), seed)
        need(reset.passed(state) and env.env.parsed_problem['goal_state'] == task['predicates'] and
             env.sim.model._model.vis.quality.offsamples == 0, 'unhealthy reset or sampling')
        rgb = {v:view_hash(env.sim.render(width=256,height=256,camera_name=v)) for v in gate.CAMERAS}
        return dict(request=task['request_id'], actual=dict(bddl=digest(path.read_bytes()),seed=seed,
                    trace=state['trace'],end=state['end'],rgb=rgb))
    finally:
        env.close()


def image_check(roster, rows):
    need(len(roster) == 12 and [r['request'] for r in rows] == list(roster), 'partial or reordered')
    need(gate.check_ledger(roster, rows) == 12, 'unverified camera panel')
    return digest(encode(rows))


def sample():
    return dict(instruction='Put the bowl on the plate', robot0_eef_pos=np.zeros(3,np.float32),
                robot0_eef_quat=np.array([0.,0.,0.,1.]), robot0_gripper_qpos=np.zeros(2,np.float32),
                agentview_image=np.full((256,256,3),128,np.uint8),
                robot0_eye_in_hand_image=np.full((256,256,3),128,np.uint8))


def synthetic(client, guard):
    from vla_diag import encode as wire
    expected = dict(interface=INTERFACE,file_sha256=ADAPTER_HASH)
    need(encode(client.info) == encode(expected), 'wrong worker identity')
    inputs, chunks = [], []
    for _ in range(2):
        client.reset()
        obs = sample()
        inputs.append(digest(wire(obs,client.spec)))
        a, _ = client.predict(obs)
        guard()
        need(a.dtype == np.float32 and a.shape == (10,7) and np.isfinite(a).all() and
             np.abs(a).max() <= 1, 'invalid commands')
        chunks.append(digest(a.astype('<f4',copy=False).tobytes()))
    need(inputs[0] == inputs[1] and chunks[0] == chunks[1], 'first block differs')
    return dict(worker=expected,inputs=inputs,blocks=chunks)


def check_profile(doc):
    from vla_diag import contract, encode as wire
    expected = dict(interface=INTERFACE,file_sha256=ADAPTER_HASH)
    need(type(doc) is dict and set(doc) == {'worker','inputs','blocks'} and
         encode(doc['worker']) == encode(expected) and
         doc['inputs'] == [digest(wire(sample(),contract(INTERFACE)))]*2, 'bad synthetic input')
    blocks = doc['blocks']
    need(type(blocks) is list and len(blocks) == 2 and type(blocks[0]) is str and
         len(blocks[0]) == 64 and set(blocks[0]) <= set('0123456789abcdef') and blocks[0] == blocks[1],
         'bad synthetic reset')
    return digest(encode(doc))


def audit(roster, doc):
    need(set(doc) == {'release','views','synthetic'} and doc['release'] == digest(encode(RESERVATION)), 'release')
    return dict(index=cpu.KIT, views=image_check(roster,doc['views']), profile=check_profile(doc['synthetic']),
                ledger=digest(encode(doc)), matched=12, synthetic_calls=2, policy_trials=0, score=None)


def run(a, roster):
    root = a.out
    authorize(root,a.release)
    sys.path[:0] = [str(HERE.parent/'codex-031-atlas'), str(HERE.parent/'vla-diag-four-suite-core-probes')]
    import native_reset as reset
    from vla_diag_atlas_session import policy_worker
    root.mkdir(mode=0o700,exist_ok=False)
    need(reset.configure(root) == cpu.STACK, 'different simulator')
    write(root/'attempt.json', RESERVATION)
    rows = []
    with exclusive_device(a.gpu) as egl:
        need(os.environ['ATLAS_POLICY_DEVICE'] == a.device, 'different GPU')
        for i, record in enumerate(roster.values()):
            visible(a.gpu, set())
            write(root/f'{i:04d}.lock', dict(request=record['task']['request_id']))
            row = visual_row(a.kit, i, record, egl)
            write(root/f'{i:04d}.json',row)
            gate.admit(record,row['actual'])
            rows.append(row)
            gc.collect()
            visible(a.gpu, set())
        write(root/'views.json', image_check(roster,rows))
        write(root/'synthetic.lock', dict(adapter=ADAPTER_HASH,calls=2))
        with policy_worker(ADAPTER,a.worker_python,a.dependencies) as client:
            profile = synthetic(client, lambda:visible(a.gpu,{client.proc.pid}))
        visible(a.gpu, set())
    doc = dict(release=a.release,views=rows,synthetic=profile)
    card = audit(roster,doc)
    write(root/'receipt.json',doc)
    write(root/'complete.json',card)
    return card


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kit',type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--out',type=Path)
    mode.add_argument('--validate-only',action='store_true')
    parser.add_argument('--gpu',type=int)
    for opt in ('worker-python','device','dependencies','release'):
        parser.add_argument('--'+opt)
    a = parser.parse_args()
    a.kit = a.kit.resolve(strict=True)
    roster = locked(a.kit)
    if a.check:
        result = audit(roster,load(a.check.read_bytes()))
    elif a.out:
        need(all((a.gpu is not None,a.device,a.worker_python,a.dependencies,a.release)), 'incomplete args')
        result = run(a,roster)
    else:
        result = dict(expected=digest(encode(RESERVATION)),score=None,matched=None)
    print(encode(result).decode())
