"""One artificial MuJoCo slider: no benchmark tasks, model weights or leaderboard scores."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import struct
import sys
from time import perf_counter_ns as clock, sleep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
from vla_diag_rua_tick_audit import audit, N, STEP, sha, need
from vla_diag_pair_host import canonical, digest, source, save, read

XML = '''<mujoco>
    <option timestep="0.002" gravity="0 0 0"/>
    <worldbody>
      <light pos="0 0 3"/>
      <camera name="agentview" pos="0 0 1.8"/>
      <camera name="robot0_eye_in_hand" pos="0 -.45 1.5" xyaxes="1 0 0 0 1 .3"/>
      <geom type="plane" size="1 1 .01" rgba=".3 .45 .55 1"/>
      <body pos=".1 0 .2">
        <joint name="slider" type="slide" axis="1 0 0" damping="1" stiffness="3"/>
        <geom type="box" size=".08 .1 .09" mass=".25" rgba=".9 .1 0 1"/>
      </body>
    </worldbody>
    <actuator><motor joint="slider"/></actuator>
</mujoco>'''


def check(card):
    t = card['trace']
    need(card['synthetic'] is True and card['task_score'] is None and card['ticks'] == N and
         t['screen'] == digest(card['screen']) and card['isolated'] is True and card['setup_ns'] > 0 and
         card['geometry'] == sha(XML.encode()), 'wrong test')
    proposals, samples = [], []
    for i, r in enumerate(t['rows'], 1):
        skill = i in (1,3,4)
        need(r['writer'] == ('skill' if skill else 'direct'), 'wrong test writer')
        if i == 1:
            need([r['front'],r['wrist']] == [card['screen']['rgb'][k] for k in ('agentview','robot0_eye_in_hand')],
                 'wrong first view')
        cmd = struct.pack('<7f', .25 if skill else -.125, 0,0,0,0,0, .625 if skill else -.375)
        proposals.append(cmd*20)
        while len(samples) < min(r['first'], N):
            samples.append(bytes(24)+(samples[-1][-4:] if samples else struct.pack('<f',-1.)))
        samples.extend([cmd]*min(r['count'],20))
    a = audit(t, 20, True, tape=b''.join(samples), proposals=proposals)
    need(all(a['pending'][k] > 0 for k in ('render','upper','skill')) and a['returns'] == 3 and
         canonical(a) == canonical(card['summary']), 'missing delayed stage or hand-back')
    return a


def example():
    os.environ.update(CUDA_VISIBLE_DEVICES='', MUJOCO_GL='glfw', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    import numpy as np
    import mujoco as mj
    import vla_diag_rua_physical_clock as live
    from vla_diag_pair_runtime import peer, Cameras

    class Slider:
        geom = [0,1]

        def __init__(self):
            self.model = mj.MjModel.from_xml_string(XML)
            self.d = mj.MjData(self.model)
            mj.mj_forward(self.model, self.d)
            self.positions = []

        def state(self):
            return sha(self.d.qpos.tobytes())

        def read(self):
            self.positions.append(float(self.d.qpos[0]))
            return dict(robot0_eef_pos=np.array([self.d.qpos[0], 0., 1.]),
                        robot0_eef_quat=np.array([0.,0.,0.,1.]), robot0_gripper_qpos=np.zeros(2))

        def advance(self, cmd):
            self.d.ctrl[0] = cmd[0]
            mj.mj_step(self.model, self.d, nstep=25)
            need(abs(self.d.time*20 - len(self.positions)) < 1e-6, 'wrong step')
            return self.read()

    class Slow(live.Views):
        def read(self, frame):
            if frame == 0:
                sleep(.125)
            return super().read(frame)

    start = clock()
    unit = Slider()
    seed = dict(end=unit.state())
    with mj.Renderer(unit.model, height=256, width=256) as renderer:
        original = Cameras(unit, renderer, seed)
        serial = [original.capture(name) for name in live.sim.VIEWS]
    with ExitStack() as stack:
        frozen = live.Views(stack, unit.model, unit.geom, seed, original.screen)
        frozen.freeze(unit.d, 0)
        unit.d.qpos[0] = .25
        mj.mj_forward(unit.model,unit.d)
        before = frozen.read(0)
        frozen.freeze(unit.d, 1)
        after = frozen.read(1)
        need(all(np.array_equal(x,y) and not np.array_equal(y,z) for x,y,z in zip(serial,before,after,strict=True)),
             'live data leaked into frozen scenes')
    unit = Slider()
    with ExitStack() as stack:
        views = Slow(stack, unit.model, unit.geom, seed, original.screen)
        workers = [stack.enter_context(peer(p, source(p), 20)) for p in (HERE/'upper.py',HERE/'skill.py')]
        setup = clock()-start
        t, tape, proposals, packets = live.run(views, unit.d, unit.read(), 'Synthetic slider only.', unit.advance, *workers)
    for r, packet in zip(t['rows'], packets, strict=True):
        expected = struct.pack('<9f', unit.positions[r['frame']],0,1,0,0,0,1,0,0)
        need(packet[-36:] == expected and sha(packet) == r['packet'], 'wrong state snapshot')
    summary = audit(t, 20, True, tape=tape, proposals=proposals)
    return dict(synthetic=True, task_score=None, ticks=len(unit.positions)-1, geometry=sha(XML.encode()),
                isolated=True, setup_ns=setup, screen=original.screen, trace=t, summary=summary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--new', type=Path)
    group.add_argument('--verify', nargs=2, metavar=('PATH','PIN'))
    args = parser.parse_args()
    if args.new:
        need(not args.new.exists(), 'no overwrite')
        card = example()
        check(card)
        save(args.new,card)
    else:
        card = read(Path(args.verify[0]))
        need(digest(card) == args.verify[1], 'changed fixture')
    print(canonical(check(card)))
    print(digest(card))
