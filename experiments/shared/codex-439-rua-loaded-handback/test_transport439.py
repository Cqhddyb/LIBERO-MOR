"""Exercise real worker IPC with a temporary, wholly artificial motor library and synthetic sensors."""
from contextlib import ExitStack
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import handback439 as h
from handback439 import runtime, host, sha, digest, need


def fixture():
    os.environ.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')
    import numpy as np
    from vla_diag_rua_fixture import INPUTS
    rt = runtime.rt
    raw = dict(zip(INPUTS[2:], (np.zeros(3), np.array([0., 0., 0., 1.]), np.zeros(2)), strict=True))
    images = {name:np.full((256,256,3), j+13, dtype=np.uint8) for j, name in enumerate(host.view.CAMERAS)}
    screen = dict(rgb={k:sha(v.tobytes()) for k, v in images.items()}, pixels=[35, 20, 61],
                  start=dict(end=digest('artificial')), mask=digest('artificial-mask'))
    s = dict(ticks=280, wall_limit_ns=120000000000, screen=screen)
    job = dict(key=digest('dummy'), screen=digest(screen))

    class Camera:
        def __init__(self):
            self.screen = screen
            self.calls = 0

        def capture(self, name):
            self.calls += 1
            return images[name].copy()

    # No real command, request, initial frame or episode. No simulator.
    motor = np.zeros((4, 280, 7), dtype='<f4')
    motor[:,:,0] = np.arange(4).reshape(-1, 1)/10
    motor[:,:,2] = np.linspace(-.25, .25, 280)
    motor[:,:,6] = 1
    text = 'grasp only the chocolate pudding and lift it straight up by twelve centimeters artificial fixture'
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'motor.bin').write_bytes(motor.tobytes())
        for mode in (*h.ARMS, 'skill'):
            (folder/(mode+'.py')).write_bytes(h.adapter(mode))
        for mode in h.ARMS:
            up, low, _ = h.args_for(folder, mode)
            camera = Camera()
            witnessed = runtime.Witness(camera, job, screen)
            applied = []

            def step(u):
                applied.append(u.tobytes())
                return raw

            with ExitStack() as stack:
                upper = stack.enter_context(rt.peer(up, sha(h.adapter(mode)), 10))
                skill = stack.enter_context(rt.peer(low, sha(h.adapter('skill')), 10)) if low else None
                tape, _, trace = rt.control(s, raw, step, witnessed, text, dict(chunk=10), upper, skill)
            expected = motor[3].tobytes()
            need(tape == b''.join(applied) == (h.mutate(expected) if mode == 'fault' else expected), 'fixture I/O')
            delegations = 0 if mode == 'direct' else 15
            need(len(trace['grants']) == delegations and all(g['returned'] for g in trace['grants']) and
                 trace['camera']['hits'] == delegations*2 and trace['camera']['captures'] == camera.calls == 56 and
                 witnessed.receipt['admitted'], 'bad fixture transport')
            print('synthetic', mode, len(applied), delegations, camera.calls)
    need(not {'libero', 'mujoco', 'robosuite', 'torch'} & set(sys.modules), 'unexpected import')


if __name__ == '__main__':
    fixture()
