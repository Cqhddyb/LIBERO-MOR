"""Match four requests at one joint state, before any policy sees an observation."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from functools import lru_cache
from itertools import product
from pathlib import Path
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-110-atlas-four-workspaces'))
from gate110 import ATLAS, ROOT, admission, configure, encode, need, prior, read, save, sha, verify_assets
import fixture_census as source
from native_reset import NEUTRAL, seed

art,gate = source.art,source.gate
cam = admission.camera
CENSUS = '0ed7b4d6089e4af0f2dac4c04ebc8c2b0ac7f43f9dc1be898876b1107929e3c4'
EXTRA = 'b0bb5eb6226c052100f88a9d8342294f0eed01d16c218e4f1076dcf155f02bda'
BUDGET = 560
PROTOCOL = 'atlas-fixture-quartets-143-v1'


def assets():
    need(verify_assets()==124,'base assets')
    root = (ROOT/'libero/libero/assets').resolve(strict=True)
    names = read(HERE/'fixtures.json',EXTRA)
    need(len(names)==26,'fixture assets')
    for name,digest in names.items():
        f = root/name
        need(f.is_relative_to(root/'articulated_objects') and f.resolve(strict=True)==f and
             sha(f.read_bytes())==digest,'fixture mismatch: '+name)
    return len(names)


def match(eligible):
    """Deterministic first complete matching. There are no policy inputs or outputs here."""
    options = []
    for i,scene in enumerate(art.SCENES.values()):
        choices = {}
        for off in range(5):
            for opened,on in product(art.INITIAL,(False,True)):
                s = art.Start(scene,(i+off)%5,opened,on)
                if s.id not in eligible:
                    continue
                for pair in s.programs():
                    if len(pair)==2 and art.axis(pair[0])!=3:
                        choices.setdefault(pair,s)
        def priority(pair):
            return (-sum([art.axis(pair[0])==(i//4+i%4)%3,
                          pair[0].startswith('open_')==(i%4 in (0,3)),
                          (pair[1]=='on')==(i%4 in (0,2))]),pair)
        options.append([(p,choices[p]) for p in sorted(choices,key=priority)])

    @lru_cache(None)
    def find(used):
        if len(used)==len(options):
            return ()
        for pair,s in options[len(used)]:
            if pair not in used:
                tail = find(used|{pair})
                if tail is not None:
                    return ((s,pair),)+tail
        return None
    result = find(frozenset())
    need(result is not None and len(result)==12,'no complete matching')
    return result


@lru_cache(None)
def panels():
    census = read(ATLAS/'fixture_census.json',CENSUS)
    need(encode(source.report(*source.inputs(),census['new_rows']))==encode(census),'historical screen')
    eligible = set(census['eligible_ids'])
    need(len(eligible)==290,'changed eligibility')
    return match(eligible)


def requests(pair):
    drawer,knob = pair
    return ((drawer,), (knob,), pair, pair[::-1])


def schedule():
    jobs = []
    for group,(s,pair) in enumerate(panels()):
        bddls = []
        for action in requests(pair):
            meta,text = s.compile(action)
            bddls.append(text.replace(meta['instruction'],'<language>'))
            jobs.append(dict(slot=len(jobs),group=group,**{k:meta[k] for k in
                        ('start_id','request_id','seed','actions','instruction','physical_sha256','bddl_sha256')}))
        need(bddls[-2]==bddls[-1] and len({j['physical_sha256'] for j in jobs[-4:]})==1,'reset mismatch')
    need(len({j['request_id'] for j in jobs})==48 and len({j['seed'] for j in jobs})==12,'duplicate job')
    return dict(protocol=PROTOCOL,source=CENSUS,fixtures=EXTRA,budget=BUDGET,jobs=jobs)


def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'changed requests')
    return plan


def body_pixels(env):
    """Measure each movable subtree, not the cabinet outline or the stove base."""
    import mujoco as mj
    model = env.sim.model._model
    mask = env.sim.render(width=256,height=256,camera_name='agentview',segmentation=True)
    need(mask.shape==(256,256,2),'segmentation dimensions')
    geom = mask[:,:,1][mask[:,:,0]==int(mj.mjtObj.mjOBJ_GEOM)]
    need(len(geom) and geom.min()>=0 and geom.max()<model.ngeom,'invalid geometry ids')
    return model,model.geom_bodyid[geom]


def visible(model,bodies,addresses):
    roots = [int(model.jnt_bodyid[np.flatnonzero(model.jnt_qposadr==i).item()]) for i in addresses]
    need(len(set(roots))==4 and min(roots)>0,'ambiguous fixture ownership')
    owner = np.full(model.nbody,-1,dtype=int)
    for k in range(1,model.nbody):
        owner[k] = roots.index(k) if k in roots else owner[model.body_parentid[k]]
    labels = owner[bodies]
    return np.bincount(labels[labels>=0],minlength=4).tolist()


def reset(s,actions,folder,egl,*,existing=False):
    meta,text = s.compile(actions)
    path = folder/'task.bddl'
    if not existing:
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes())==meta['bddl_sha256'],'wrong task bytes')
    seed(meta['seed'])
    env = cam.make_deterministic_env(str(path),use_camera=egl is not None,gpu_id=egl or 0)
    try:
        evidence = gate.inspect(env,s,actions,meta)
        state = dict(request_id=meta['request_id'],**evidence)
        row = dict(state=state)
        if egl is not None:
            images = admission.pictures(env)
            pixels = visible(*body_pixels(env),state['joints'])
            row['view'] = dict(rgb=images,pixels=pixels,samples=int(env.sim.model._model.vis.quality.offsamples))
        return env,row
    except BaseException:
        env.close()
        raise


def step(env,u,addresses):
    obs,_,_,_ = env.env.step(u)
    state = np.asarray(env.get_sim_state(),dtype='<f8')
    d = env.sim.data._data
    need(np.isfinite(state).all() and not d.warning.number.any(),'physics warning')
    return obs,sha(state.tobytes()),d.qpos[addresses].tolist()


def passive(env,pair,addresses):
    series = []
    states = []
    for _ in range(BUDGET):
        _,digest,q = step(env,np.array(NEUTRAL),addresses)
        flags = art.joint_truth(q)
        series.append(str(int(flags[pair[0]])+2*int(flags[pair[1]])))
        states.append(digest)
    return dict(trace=sha(encode(states)),truth=''.join(series))


def digest(v):
    return isinstance(v,str) and bool(re.fullmatch('[0-9a-f]{64}',v))


def cpu_failures(index,cpu,*,panel=None):
    s,pair = panel if panel is not None else panels()[index]
    need(set(cpu)=={'index','handover','passive'} and cpu['index']==index,'wrong CPU group')
    why = set()
    baseline = None
    for actions,row in zip(requests(pair),cpu['handover'],strict=True):
        need(set(row)=={'state'} and 'exception' not in row['state'],'missing physics')
        why.update(gate.checks(s,actions,row['state']))
        key = encode({k:v for k,v in row['state'].items() if k!='request_id'})
        if baseline is None:
            baseline = key
        elif key!=baseline:
            why.add('different_reset')
    ctl = cpu['passive']
    need(set(ctl)=={'trace','truth'} and digest(ctl['trace']) and
         re.fullmatch('[0-3]{%d}'%BUDGET,ctl['truth']),'invalid passive control')
    for bit,name in [(1,'drawer'),(2,'knob')]:
        if '111' in ''.join(str(int(bool(int(x)&bit))) for x in ctl['truth']):
            why.add('passive_'+name)
    return sorted(why)


def reasons(index,cpu,gpu,*,panel=None):
    panel = panel if panel is not None else panels()[index]
    fail = cpu_failures(index,cpu,panel=panel)
    if fail:
        need(gpu is None,'excluded start was rendered')
        return fail
    need(isinstance(gpu,list) and len(gpu)==4,'missing renders')
    for row,reference in zip(gpu,cpu['handover'],strict=True):
        need(set(row)=={'state','view'},'render fields')
        if encode(row['state'])!=encode(reference['state']):
            fail.append('cpu_mismatch')
        view = row['view']
        pix,rgb = view['pixels'],view['rgb']
        need(set(view)=={'pixels','rgb','samples'} and set(rgb)==set(cam.VIEWS) and
             all(digest(d) for d in rgb.values()) and len(pix)==4 and
             all(type(k) is int and k>=0 for k in pix) and sum(pix)<=256**2,'invalid view')
        if len(set(rgb.values()))!=2 or view['samples']!=0:
            fail.append('camera_setup')
        if encode(view)!=encode(gpu[0]['view']):
            fail.append('image_mismatch')
        for op in panel[1]:
            if not pix[art.axis(op)]:
                fail.append('invisible_'+op)
    return sorted(set(fail))


def report(rows,*,pilot=False):
    ids = range(1 if pilot else 12)
    eligible,rejected = [],{}
    for i,p in zip(ids,rows,strict=True):
        need(set(p)=={'cpu','gpu'},'gate receipt')
        why = reasons(i,p['cpu'],p['gpu'])
        if why:
            rejected[str(i)] = why
        else:
            eligible.append(i)
    return dict(plan=sha(encode(locked())),groups=eligible,rejected=rejected,rows=rows,
                eligible_requests=4*len(eligible),policy_calls=0)


def measure(root,phase,gpu,pin,*,study=None):
    # Geometry variants provide their own signed roster, observation and scoring.
    # The runner, asset checks, neutral control and release sequence are common.
    study = study if study is not None else sys.modules[__name__]
    pilot = phase=='pilot'
    study.locked()
    assets()
    mode = 'cpu' if gpu is None else 'egl'
    stage = root/(phase+'-'+mode)
    if pilot:
        need(pin is None,'pilot does not use a release pin')
        rows = []
    else:
        prev = read(root/'pilot.json')
        need(pin==sha(encode(prev)) and encode(prev)==encode(study.report(prev['rows'],pilot=True)),'unverified pilot')
        rows = prev['rows']
    ids = range(1) if pilot else range(1,12)
    if gpu is not None:
        controls = read(root/(phase+'-cpu')/'controls.json')
        need(len(controls)==len(ids),'incomplete CPU roster')
    stage.mkdir(parents=True)
    need(configure(stage)==prior()['stack'],'simulation stack')
    with (nullcontext() if gpu is None else cam.exclusive_device(gpu)) as egl:
        collected = []
        for i in ids:
            s,pair = study.panels()[i]
            folder = stage/str(i)
            folder.mkdir()
            why = []
            if gpu is not None:
                cpu = controls[i-ids.start]
                need(cpu==read(root/(phase+'-cpu')/str(i)/'receipt.json'),'changed CPU gate')
                why = study.cpu_failures(i,cpu)
            results = []
            if gpu is None or not why:
                for k,actions in enumerate(requests(pair)):
                    slot = folder/str(k)
                    slot.mkdir()
                    env,record = study.reset(s,actions,slot,egl)
                    try:
                        if k==0 and gpu is None:
                            neutral = passive(env,pair,record['state']['joints'])
                    finally:
                        env.close()
                    save(slot/'reset.json',record)
                    results.append(record)
            if gpu is None:
                receipt = dict(index=i,handover=results,passive=neutral)
                why = study.cpu_failures(i,receipt)
                collected.append(receipt)
            else:
                receipt = dict(cpu=cpu,gpu=results or None)
                why = study.reasons(i,cpu,receipt['gpu'])
                rows.append(receipt)
            save(folder/'receipt.json',receipt)
            print(mode,i,s.id,why,flush=True)
    if gpu is None:
        save(stage/'controls.json',collected)
    else:
        save(root/('pilot.json' if pilot else 'admission.json'),study.report(rows,pilot=pilot))


def verify(path,*,pilot=False):
    doc = read(path)
    need(encode(doc)==encode(report(doc['rows'],pilot=pilot)),'changed report')
    if not pilot:
        need(doc['rows'][0]==verify(HERE/'pilot.json',pilot=True)['rows'][0],'pilot substitution')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--freeze',action='store_true')
    group.add_argument('--run',type=Path)
    group.add_argument('--verify',type=Path)
    ap.add_argument('--phase',choices=('pilot','rest'),default='rest')
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--pin')
    a = ap.parse_args()
    if a.freeze:
        save(HERE/'plan.json',schedule())
        print(sha(encode(locked())))
    elif a.run:
        measure(a.run.resolve(),a.phase,a.gpu,a.pin)
    else:
        doc = verify(a.verify,pilot=a.phase=='pilot')
        print(sha(encode(doc)),doc['groups'],doc['rejected'])
