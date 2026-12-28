"""Rebuild a hand-back bank from public assets or evaluate an external stateless selector.

The evaluator can access generation parameters and contact labels. Only text
and two raw RGB images cross the JSONL boundary. No task database is loaded.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'experiments/shared/codex-218-rua-visual-interrupt'))
import review218 as source
from review218 import api, panel, ref, task, encode, need, pin, read, save, sha
import vla_diag_rua_jsonl as wire

VERSION = 'push-handover-rebuild-v1'
LIVE = 'e90b41fafa9a84dc81640cea7f422cdc3a252b4763fb5963c894c9549efa9729'
SIZE = 256*256*3


def roster():
    controls,meta = source.references()
    need(not meta['exclusions'] and meta['prefixes']==64,'unexpected eligibility')
    rows = []
    for i,doc in enumerate(controls):
        for g in range(4):
            m = doc['arms'][2*g]['motion']
            rows.append(dict(index=4*i+g,start=i,goal=g,reset=m['reset'],prefix=m['prefixes'][0],
                             events=pin([m[k][:api.CUT] for k in ('signals','contacts')])))
    return dict(schema=VERSION,reference=source.REFERENCE,live=LIVE,cut=api.CUT,cameras=list(api.RGB),
                prompts=[panel.question(w) for w in range(2)],rows=rows)


@lru_cache(None)
def commitment():
    return pin(roster())


@lru_cache(None)
def observed():
    """Read the published image and wire commitments only for comparison, not generation."""
    need(pin(source.verify())==LIVE,'different live evidence')
    views = {}
    for part in ('pilot','rest'):
        batch = read(ref.HERE/f'live-{part}.json.gz')
        for r,j in zip(batch['rows'],source.locked()[part],strict=True):
            host = r['host']
            views[4*j['start']+j['goal'],j['want']] = {k:host[k] for k in ('views','question','packet')}
    need(len(views)==128,'wrong input count')
    return views


def pair(raw):
    need(type(raw) is bytes and len(raw)==2*SIZE,'wrong camera shape')
    return [raw[:SIZE],raw[SIZE:]]


def describe(images,want):
    q,buf,v = api.packet(panel.question(want),images)
    return dict(views=v,question=q,packet=sha(buf)),buf


def evidence(trial,raw):
    inputs = [describe(pair(raw),w)[0] for w in range(2)]
    need(inputs==[observed()[trial['index'],w] for w in range(2)],'not the published input')
    return dict(trial=trial,inputs=inputs)


def simulate(trial,folder):
    """Fresh feedback control. Never access tapes, private pixels or post-cut actions."""
    import mujoco as mj
    import numpy as np
    from OpenGL import GL
    import reference218 as build
    folder.mkdir()
    save(folder/'reserved.json',trial)
    i,g = trial['start'],trial['goal']
    with build.open_scene(folder,*ref.job(i,g,'keep')) as (m,_,screen):
        need(ref.old.screen(screen) and screen['reset']==trial['reset'],'reset drift')
        obj,sign = panel.slide.GOALS[g]
        geoms = dict(target_geoms=[k for k,v in enumerate(m.geom) if v==obj],
                     left_geoms=[k for k,v in m.finger.items() if v==1],right_geoms=[k for k,v in m.finger.items() if v==2])
        commands,states,signals,contacts = [],[],[],[]
        controller = build.engine.controls(m)
        for _ in range(api.CUT):
            u = next(controller)
            need(u.shape==(7,) and u.dtype==np.dtype('<f4') and np.isfinite(u).all() and abs(u).max()<=1,
                 'invalid reference command')
            commands.append(u.tobytes())
            m.env.env.step(u.copy())
            states.append(m.state())
            signals.append(m.signals())
            centre = m.d.xpos[m.ids[obj]]
            contacts.append(task.geometry.from_mujoco(m.d,centre=centre.tolist(),dz=float(centre[2]-m.origin[obj,2]),
                                                      direction=sign,**geoms))
        need([len(states),sha(b''.join(commands)),pin(states)]==trial['prefix'] and
             pin([signals,contacts])==trial['events'] and round((m.d.time-m.time)*1e6)==7500000,'prefix drift')
        images = []
        with mj.Renderer(m.m,height=256,width=256) as renderer:
            need(b'llvmpipe' in (GL.glGetString(GL.GL_RENDERER) or b''),'not software EGL')
            opt = mj.MjvOption()
            opt.geomgroup[:] = 0
            opt.geomgroup[1] = 1
            opt.sitegroup[:] = 0
            for camera in api.RGB:
                renderer.update_scene(m.d,camera=camera,scene_option=opt)
                rgb = renderer.render()
                need(rgb.shape==(256,256,3) and rgb.dtype==np.uint8 and rgb.std()>1,'bad sensor')
                images.append(rgb.tobytes())
        need(m.state()==states[-1],'sensor advanced physics')
    raw = b''.join(images)
    doc = evidence(trial,raw)
    with (folder/'images.rgb').open('xb') as f:
        f.write(raw)
    save(folder/'verified.json',doc)
    return doc


def validate(doc,pilot):
    rows = roster()['rows'][:8 if pilot else 64]
    need(set(doc)=={'plan','records'} and doc['plan']==commitment() and type(doc['records']) is list
         and len(doc['records'])==len(rows),'wrong reconstruction')
    unique = set()
    for trial,record in zip(rows,doc['records'],strict=True):
        inputs = [observed()[trial['index'],w] for w in (0,1)]
        need(encode(record)==encode(dict(trial=trial,inputs=inputs)),'missing or relabeled hand-back')
        unique.update(r['question'] for r in inputs)
    need(len(unique)==len(rows)*2,'duplicate selector input')
    return pin(doc)


def inspect(root,pilot):
    doc = read(root/('pilot.json' if pilot else 'complete.json'))
    validate(doc,pilot)
    for record in doc['records']:
        j = record['trial']
        folder = root/str(j['index'])
        need(encode(read(folder/'reserved.json'))==encode(j) and
             encode(read(folder/'verified.json'))==encode(record) and
             evidence(j,(folder/'images.rgb').read_bytes())==record,'modified bank')
    return doc


def build_bank(root,pilot_pin):
    import reference218 as build
    import vla_diag_atlas_rgbd as sensor
    pilot = pilot_pin is None
    if pilot:
        root.mkdir(parents=True)
        doc = dict(plan=commitment(),records=[])
    else:
        doc = inspect(root,True)
        need(pin(doc)==pilot_pin and not (root/'complete.json').exists(),'unaccepted or completed bank')
    build.setup(root/('pilot-env' if pilot else 'rest-env'))
    sensor.software_device()
    for trial in roster()['rows'][len(doc['records']):8 if pilot else 64]:
        record = simulate(trial,root/str(trial['index']))
        doc['records'].append(record)
        print('matched',trial['index'],file=sys.stderr,flush=True)
    validate(doc,pilot)
    save(root/('pilot.json' if pilot else 'complete.json'),doc)
    return pin(inspect(root,pilot))


def cells():
    rows = []
    for item,ctrl in zip(roster()['rows'],source.references()[1]['rows'],strict=True):
        k,i,g = (item[v] for v in ('index','start','goal'))
        need((i,g)==(ctrl['start'],ctrl['goal']),'different ordering')
        for w in (0,1):
            rows.append(dict(start=i,goal=g,want=w,contact=ctrl['contact'],opportunity=ctrl['opportunity'],
                             **observed()[k,w]))
    return sorted(rows,key=lambda r:pin([VERSION,r['question']]))


def score(receipts):
    questions = cells()
    need(type(receipts) is list and len(questions)==len(receipts),'missing decisions')
    grid = []
    for c,r in zip(questions,receipts,strict=True):
        key = c['question']
        need(set(r)=={'question','answer','packet'} and r['question']==key and r['packet']==c['packet']
             and type(r['answer']) is str and len(r['answer'])<=64,'unbound reply')
        selected = r['answer'].strip().upper()
        expected = panel.intent(c['goal'],c['want'])
        grid.append(dict(c,query=key,answer=selected if selected in panel.MENU else 'INVALID',
                         correct=selected==expected,expected=expected))
    def stats(part):
        return dict(n=len(part),valid=sum(r['answer']!='INVALID' for r in part),correct=sum(r['correct'] for r in part))
    return dict(plan=commitment(),decisions=stats(grid),by_intent={k:stats([r for r in grid if r['expected']==k])
                for k in panel.MENU},paired=source.crossed(grid),live_execution=False)


def read_output(out):
    bundle = read(out/'answers.json')
    need(set(bundle)=={'plan','rows'} and bundle['plan']==commitment() and read(out/'reservation.json')==commitment()
         and len(list(out.glob('*.sent')))==128,'bad run manifest')
    result = score(bundle['rows'])
    for k,r in enumerate(bundle['rows']):
        need(read(out/f'{k:03}.sent')==r['question'] and read(out/f'{k:03}.json')==r,'wrong individual receipt')
    return result


def dispatch(bank,out,argv,timeout):
    inspect(bank,False)
    out.mkdir(parents=True)
    save(out/'reservation.json',commitment())
    rows = []
    with wire.worker(argv,timeout) as exchange:
        for k,c in enumerate(cells()):
            raw = (bank/str(4*c['start']+c['goal'])/'images.rgb').read_bytes()
            meta,buf = describe(pair(raw),c['want'])
            need(meta=={n:c[n] for n in meta},'wrong payload')
            save(out/f'{k:03}.sent',c['question'])
            reply = wire.parse_reply(exchange(buf+b'\n'),c['question'])
            row = dict(question=c['question'],answer=reply,packet=meta['packet'])
            save(out/f'{k:03}.json',row)
            rows.append(row)
    score(rows)
    save(out/'answers.json',dict(plan=commitment(),rows=rows))
    return read_output(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='mode',required=True)
    sub.add_parser('freeze')
    for name in ('pilot','finish','verify','run','score'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--pin',required=True)
        if name!='score':
            cmd.add_argument('--bank',type=Path,required=True)
        if name=='finish':
            cmd.add_argument('--pilot-pin',required=True)
        if name in ('score','run'):
            cmd.add_argument('--out',type=Path,required=True)
        if name=='run':
            cmd.add_argument('--timeout',type=int,default=120)
            cmd.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    if a.mode=='freeze':
        print(commitment())
        return
    need(a.pin==commitment(),'wrong plan')
    if a.mode in ('pilot','finish'):
        print(build_bank(a.bank,None if a.mode=='pilot' else a.pilot_pin))
    elif a.mode=='verify':
        print(pin(inspect(a.bank,False)))
    else:
        result = read_output(a.out) if a.mode=='score' else dispatch(a.bank,a.out,a.worker,a.timeout)
        print(encode(result).decode())


if __name__=='__main__':
    main()
