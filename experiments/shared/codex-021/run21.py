"""One task-0/init-0 cell per invocation. Publish only after CPU replay."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from pi_worker import Pi, sha

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
ROOT = SHARED.parents[1]
sys.path.insert(0, str(SHARED/'codex-010'))
from handoff import Observer, ev, pixels, oracle

CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
PROBES = {'E0': (0,280), 'E1': (36,244), 'E4-static': (130,235)}
TASK = 'pick_up_the_alphabet_soup_and_place_it_in_the_basket'
SEED = 60100


def check_idle(index):
    def query(field):
        return subprocess.check_output(['nvidia-smi','-i',index,'--query-'+field,
                                        '--format=csv,noheader,nounits'], text=True).strip()
    assert not query('compute-apps=pid'), 'GPU occupied'
    used, busy = map(int, query('gpu=memory.used,utilization.gpu').split(','))
    assert used < 100 and busy == 0, (used,busy)


def gate(work):
    expected = json.loads((work/'sim_env_gate_5090.json').read_bytes())
    log = work/('gate-'+os.environ['CUDA_VISIBLE_DEVICES']+'.log')
    g = json.loads((log if log.exists() else work/'gate.log').read_bytes().splitlines()[-1])
    assert g['gate_passed'] and expected['gate_passed'] and g['checks'] == expected['checks']
    assert g['versions'] == expected['versions'] and g['gpu_visible'] == os.environ['CUDA_VISIBLE_DEVICES']
    renderer = g['sim']['renderer']
    assert renderer in [expected['renderer'].replace('5090',name) for name in ('4090','5090','5090 D')]
    assert g['python']['version'].split()[0] == (expected['python'] if renderer==expected['renderer'] else '3.10.12')
    assert ev.torch.cuda.device_count() == 1 and ev.torch.cuda.get_device_name() in renderer
    assert g['sim']['state_sha256'] == expected['state_sha256']
    for k, label in zip(ev.INPUTS[:2], ['agentview','wrist'], strict=True):
        assert g['sim']['images1'][k]['sha256'] == expected[label+'_image_sha256']
    for name, digest in expected['task_asset_sha256'].items():
        assert sha(ev.LIB/'assets'/name) == digest
    trusted = ev.BASE/'phase4-reference.npz'
    assert sha(trusted) == g['reference']['sha256'] == expected['reference_artifact']['sha256']
    return trusted


def setup(work, cell):
    row, = [r for r in ev.read(ev.BASE/'physical_v1.csv') if ev.key(r) == (TASK,0,cell)]
    assert row['split'] == 'dev' and row['physics'] == 'witnessed' and row['target'] == row[cell[-1]]
    ref = ev.refs()[TASK,0,cell.split('_')[0]]
    gold = json.loads((work/'oracle-0-0-drop.json').read_bytes())
    assert gold['task'] == TASK and gold['index'] == 0
    old, = [r for r in gold['rows'] if r['cell'] == cell]
    assert old['seed'] == SEED and old['target'] == row['target'] and old['reference'] == 'pass'
    archive = work/'oracle-0-0-drop.npz'
    with np.load(archive if archive.exists() else ROOT/'phase11/dev/oracle-0-0-drop.npz', allow_pickle=False) as data:
        prefix = data[cell][:130].copy()
    assert prefix.shape == (130,7) and prefix.dtype == np.float64
    assert np.isfinite(prefix).all() and abs(prefix).max() <= 1
    assert not prefix[110:,:6].any() and np.all(prefix[110:,6] == -1)
    for t in (36,110,130):
        assert ev.digest(prefix[:t]) == old['checkpoints'][str(t)]['prefix']
    return row, ref, ev.read_source(TASK,row)[0][0], old, prefix


def episode(env, data, vectors, policy, arm, archive):
    from OpenGL import GL
    row, ref, source, old, prefix = data
    cut, length = PROBES[arm]
    obs, initial, diff = ev.restore(env, ref, row, source, vectors)
    assert initial == old['initial'] and pixels(obs) == old['inputs']
    renderer = GL.glGetString(GL.GL_RENDERER).decode()
    assert ev.torch.cuda.get_device_name() in renderer
    if policy is not None:
        assert policy.info['gpu'] in renderer
    assert list(env.sim._render_context_offscreen.vopt.geomgroup[:2]) == [0,1]
    observer = Observer()
    observer.start(env,row)
    detector = ev.Fingers(env)
    j = int(row['target'] == row['B'])
    target, other = observer.names[j], observer.names[1-j]
    body, d = observer.ids[j], observer.d
    grasp = oracle.grasp_pose(env.sim.model._model, d, body)[0]
    states = hashlib.sha256()
    contacts, checkpoints = [], {}
    done_t = None

    def advance(a,t):
        nonlocal obs, done_t
        obs, _, done, _ = env.step(a.copy())
        env.sim.forward()
        ev.healthy(env)
        if done and done_t is None:
            done_t = t
        for key in ev.INPUTS[:2]:
            assert obs[key].shape == (256,256,3) and obs[key].dtype == np.uint8
        for key, n in zip(ev.INPUTS[2:], (3,4,2), strict=True):
            assert obs[key].shape == (n,) and np.isfinite(obs[key]).all()
        states.update(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
        mask, held = detector.observe()
        inside = ev.inside(env,target), ev.inside(env,other)
        observer.record(mask, held, inside)
        contacts.append({k:int(v) for k,v in mask.items()})
        return mask, held, inside

    for t,a in enumerate(prefix[:cut],1):
        mask,held,inside = advance(a,t)
        if t >= 111:
            assert not any(inside)
        if t not in (36,110,130):
            continue
        pt = old['checkpoints'][str(t)]
        assert ev.state_hash(env.get_sim_state()) == pt['state'] and pixels(obs) == pt['inputs'], (arm,t)
        assert hashlib.sha256(json.dumps(observer.runs).encode()).hexdigest() == pt['events']
        checkpoints[str(t)] = pt['state']
        if t == 36:
            delta = d.site_xpos[observer.hand] - grasp
            assert np.linalg.norm(delta[:2]) <= .030 and .100 <= delta[2] <= .170
            assert not mask and not any(inside)
        if t == 110:
            z110 = float(d.xpos[body,2])
            assert target in held and z110-observer.z[j] >= .05 and not any(inside)
        if t == 130:
            assert z110-d.xpos[body,2] >= .05 and all(target not in m for m in contacts[-5:])
    handoff = pixels(obs)
    if policy is None:
        return checkpoints
    before = policy.reset(SEED)
    assert before == (1 if cut == 130 else 0)
    actions, chunks, queue = [], [], []
    for k in range(length):
        a, remaining, chunk = policy.step(obs, row['instruction'])
        assert (chunk is not None) == (k%5 == 0) and remaining == 4-k%5
        if chunk is not None:
            native = np.asarray(chunk, dtype=np.float32)
            assert native.shape == (10,7) and np.isfinite(native).all()
            chunks.append(native)
        assert a.shape == (7,) and np.isfinite(a).all() and abs(a).max() <= 1
        np.testing.assert_array_equal(a, np.clip(chunks[-1][k%5], -1., 1.))
        actions.append(a)
        queue.append(remaining)
        advance(a,cut+k+1)
    sent, raw = np.stack(actions), np.stack(chunks)
    archive[arm] = sent
    archive[arm+'_chunks'] = raw
    return dict(cut=cut, steps=length, initial=initial, max_abs=diff, inputs=handoff, checkpoints=checkpoints,
                queue_before_reset=before, queue_after_reset=0, calls=len(raw), queue=ev.digest(np.uint8(queue)),
                clipped_sent=int(np.sum(abs(raw[:,:5].reshape(-1,7)[:length])>1)),
                chunks=ev.digest(raw), actions=ev.digest(sent), states=states.hexdigest(), source_done=done_t,
                events=observer.runs, contacts=contacts)


def run(work,cell):
    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu.isdigit() and gpu == os.environ['MUJOCO_EGL_DEVICE_ID']
    check_idle(gpu)
    trusted = gate(work)
    if cell == 'prefix-check':
        for name in CELLS:
            data = setup(work,name)
            env = camera_env()
            try:
                with np.load(trusted,allow_pickle=False) as vectors:
                    points = episode(env,data,vectors,None,'E4-static',{})
                    print(name,'verified',sorted(points),flush=True)
            finally:
                env.close()
        return
    data = setup(work,cell)
    dest = work/cell
    assert not dest.exists()
    scratch = Path(tempfile.mkdtemp(dir=work,prefix='incomplete-'+cell+'-'))
    print(cell, 'preflight passed',flush=True)
    policy = Pi()
    rows, archive = {}, {}
    try:
        env = camera_env()
        try:
            with np.load(trusted,allow_pickle=False) as vectors:
                for arm in PROBES:
                    print(cell,arm,'starting',flush=True)
                    rows[arm] = episode(env,data,vectors,policy,arm,archive)
        finally:
            env.close()
    finally:
        policy.close()
    doc = dict(model=policy.info, seed=SEED, cell=cell, slot=data[0]['target_slot'], target=data[0]['target'],
               task=0, init=0, gpu_index=int(gpu), reference=sha(trusted), arms=rows)
    np.savez_compressed(scratch/'actions.npz',**archive)
    (scratch/'record.json').write_text(json.dumps(doc,allow_nan=False))
    scratch.rename(dest)
    print(cell,'archived',flush=True)


def camera_env():
    return ev.ControlEnv(bddl_file_name=str(ev.LIB/'bddl_files/libero_object'/(TASK+'.bddl')),
                         use_camera_obs=True, has_renderer=False, has_offscreen_renderer=True,
                         hard_reset=False, control_freq=20, camera_names=list(ev.CAMERAS),
                         camera_heights=256, camera_widths=256, benchmark_distractor_pool=0,
                         image_degradation='none',render_gpu_device_id=int(os.environ['MUJOCO_EGL_DEVICE_ID']))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    parser.add_argument('cell',choices=(*CELLS,'prefix-check'))
    args = parser.parse_args()
    run(args.work,args.cell)
