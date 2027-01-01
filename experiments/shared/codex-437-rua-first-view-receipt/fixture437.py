"""Only the static artificial slider. Render once per camera per trial; no control steps or models."""
import argparse
from contextlib import ExitStack
from copy import deepcopy
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-430-rua-physical-clock')]
import fixture430
import vla_diag_rua_first_view_receipt as gate
from vla_diag_pair_host import digest, read, save, need, sha, source

CASES = ((),('handover',),('front',),('wrist',),('segmentation',),('visibility',),('front','segmentation'))


def contract():
    paths = [Path(__file__),Path(fixture430.__file__),Path(gate.__file__),
             HERE.parents[2]/'scripts/vla_diag_rua_physical_clock.py',HERE.parents[2]/'scripts/vla_diag_pair_runtime.py']
    return dict(files={p.name:source(p) for p in paths},geometry=sha(fixture430.XML.encode()),
                control_ticks=0, model_calls=0, benchmark_score=None)


def prepare(screen,changes):
    ref = deepcopy(screen)
    for k in changes:
        marker = digest(['injected',k])
        if k=='visibility':
            ref['pixels'][0] -= 1
        elif k=='handover':
            ref['start']['end'] = marker
        elif k=='segmentation':
            ref['mask'] = marker
        else:
            ref['rgb'][gate.CAMERAS[int(k=='wrist')]] = marker
    return ref,digest(['artificial-only',list(changes),digest(ref)])


def verify(doc):
    screen = doc['calibration']
    need(doc['contract']==contract() and set(screen['start'])=={'end'} and
         gate.project(screen)['screen']==digest(screen), 'wrong test contract or calibration')
    for result,changes in zip(doc['cases'],CASES,strict=True):
        expected,trial = prepare(screen,changes)
        witness = result['receipt']
        decoded = gate.verify(witness,trial,digest(expected),result['seal'])
        need(witness['reference']==gate.project(expected) and witness['observed']==gate.project(screen) and
             result['reads']==result['freezes']==1 and decoded['different']==list(changes) and
             decoded['admitted']==(not changes) and not any(decoded[k] for k in ('missing','invalid','payload_error')),
             'wrong attribution or repeated capture')
        need(result['workers']==([] if changes else ['upper','skill']) and
             (result['same_packet'] is (None if changes else True)), 'unexpected worker call or stale packet')
    return dict(cases=len(CASES),faults=len(CASES)-1,refused_before_upper=len(CASES)-1,control_ticks=0)


def run():
    need(sys.platform=='win32' and sys.version.split()[0]=='3.10.22' and sys.flags.isolated and
         sys.flags.dont_write_bytecode,'registered Windows runtime only')
    os.environ.update(CUDA_VISIBLE_DEVICES='',MUJOCO_GL='glfw',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    import mujoco as mj
    import numpy as np
    import vla_diag_rua_physical_clock as live
    from vla_diag_pair_runtime import Cameras

    class Stationary:
        geom = [0,1]
        def state(self):
            return sha(self.d.qpos.tobytes())

    class Counted(live.Views):
        freezes = reads = 0
        def freeze(self,data,frame):
            self.freezes += 1
            return super().freeze(data,frame)
        def read(self,frame):
            self.reads += 1
            return super().read(frame)

    model = mj.MjModel.from_xml_string(fixture430.XML)
    unit = Stationary()
    unit.d = mj.MjData(model)
    mj.mj_forward(model,unit.d)
    start = dict(end=unit.state())
    with mj.Renderer(model, height=256, width=256) as r:
        original = Cameras(unit,r,start)
        for cam in gate.CAMERAS:
            original.capture(cam)
    obs = dict(robot0_eef_pos=np.array([0.,0.,1.]),robot0_eef_quat=np.array([0.,0.,0.,1.]),
               robot0_gripper_qpos=np.zeros(2))
    doc = dict(contract=contract(),calibration=original.screen,cases=[])
    for changes in CASES:
        ref,trial = prepare(original.screen,changes)
        calls,packets = [],[]
        def upper(raw,cut):
            calls.append('upper')
            packets.append(raw)
            return None,1
        def skill(raw,cut):
            calls.append('skill')
            packets.append(raw)
            return np.zeros((10,7),np.float32),1
        with ExitStack() as stack:
            base = Counted(stack,model,unit.geom,start,ref)
            views = gate.WitnessedViews(base,trial,digest(ref))
            views.freeze(unit.d,0)
            try:
                live.answer(views,'Static synthetic sensor check.',obs,dict(frame=0),upper,skill,10,perf_counter_ns())
            except ValueError as exc:
                need(changes and str(exc)=='initial screen mismatch; no policy call', 'unexpected rejection')
            else:
                need(not changes,'failed to reject artificial mismatch')
            need(unit.d.time==0 and start['end']==unit.state(),'moved geometry')
            witness = views.receipt
            doc['cases'].append(dict(receipt=witness,seal=digest(witness),workers=calls,reads=base.reads,
                                    freezes=base.freezes,same_packet=None if not packets else len(set(packets))==1))
    return doc


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--new',type=Path)
    mode.add_argument('--verify',nargs=2,metavar=('FILE','PIN'))
    a = cli.parse_args()
    if a.new:
        need(not a.new.exists(),'new file required')
        doc = run()
        save(a.new,doc)
    else:
        doc = read(Path(a.verify[0]))
        need(digest(doc)==a.verify[1],'bad witness set')
    print(digest(doc),verify(doc))
