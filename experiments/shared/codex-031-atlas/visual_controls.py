"""AT09d. Evaluate forced visual skills, not language selection or an autonomous RUA."""
from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np

from bank_audit import HERE, encode, need, sha
import calibrated_views as cameras
from native_reset import configure, save
from reset_census import prior
import pose_controls as pc
import vla_diag_atlas_rgbd as sensor

PROTOCOL='AT09d-public-pick-place-v1'
SENSOR_PIN='43874834cdd07d97148cb4983bc766fa280d0fb64fb4f6c1870466f72a0324b5'
TOOL=HERE.parents[2]/'scripts/vla_diag_atlas_table_tool.py'
TOOL_PIN='bb77fd4650103f127d89b88661c389bb4c1be6fc060686d802b518c40d1027c5'
REASONS=('no_plane','plane_disagreement','brown_box','blue_box','plate','basket')


def key(trial):
    return trial.key(policy=PROTOCOL,adapter=TOOL_PIN,budget=pc.N,reset_seed=0)


def load_receipt():
    raw=(HERE/'calibrated_views.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==SENSOR_PIN and sha(TOOL.read_bytes().replace(b'\r\n',b'\n'))==TOOL_PIN,'tool or sensor pin')
    doc=json.loads(raw)
    need(cameras.report(doc['rows'])==doc,'sensor report')
    return doc['rows']


def payload(root,entry):
    arrays={}
    for prefix,name in zip(('external','wrist'),sensor.CAMERAS,strict=True):
        with np.load(root/str(entry['init'])/(name+'.npz'),allow_pickle=False) as f:
            need(sorted(f.files)==sorted(sensor.FIELDS),'unexpected metadata')
            view=dict(f)
        need(sensor.measure(view)['fields']==entry['views'][name]['fields'],'different image or calibration')
        arrays.update({prefix+'_'+k:view[k] for k in sensor.FIELDS})
    buf=io.BytesIO()
    np.savez(buf,**arrays)
    return buf.getvalue()


def validate(result):
    if set(result)=={'missing'}:
        need(result['missing'] in REASONS,'unknown tool failure')
        return
    need(set(result)=={'locations'},'unexpected tool response')
    p=result['locations']
    names=pc.smoke.SCENE.objects[:4]
    need(set(p)==set(names)|{'plane','orientation'} and type(p['plane']) is float
         and 0<p['plane']<1.7,'unknown or malformed geometry')
    for k in (*names,'orientation'):
        need(type(p[k]) is list and len(p[k])==(4 if k=='orientation' else 2)
             and all(type(v) in (int,float) and -1<=v<=1 for v in p[k]),'tool geometry range')
    need(abs(np.linalg.norm(p['orientation'])-1)<1e-6,'invalid orientation')


def infer(data):
    env={k:os.environ[k] for k in ('PATH','SYSTEMROOT','PYTHONPATH','LD_LIBRARY_PATH') if k in os.environ}
    env.update(CUDA_VISIBLE_DEVICES='',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',
               PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1')
    # Keep numerical dependencies; do not grant task-specific paths through PYTHONPATH.
    if 'PYTHONPATH' in env:
        env['PYTHONPATH']=os.pathsep.join(p for p in env['PYTHONPATH'].split(os.pathsep)
                                         if p and Path(p).resolve()!=HERE.parents[2])
    with tempfile.TemporaryDirectory() as cwd:
        response=subprocess.run([sys.executable,str(TOOL)],cwd=cwd,env=env,input=data,
                                stdout=subprocess.PIPE,timeout=40,check=True)
    need(len(response.stdout)<2048,'oversized tool response')
    result=json.loads(response.stdout)
    validate(result)
    return result


def targets(prediction,g):
    validate(prediction)
    need('locations' in prediction,'detection failure; no oracle fallback')
    p=prediction['locations']
    target,dest=pc.smoke.SCENE.assignments(g)[0]
    return list(pc.program(np.array(p[target]),np.array(p[dest]),p['plane'],p['orientation'],dest=='basket'))


def group(rows):
    valid=[r for r in rows if 'physical' in r]
    counts={}
    for row in valid:
        for k,v in pc.scores(row).items(): counts[k]=counts.get(k,0)+int(v)
    pairs=same=opportunities=0
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        if 'physical' not in a or 'physical' not in b: continue
        pairs+=1
        common=a['physical']['prefix']==b['physical']['prefix']
        same+=common
        opportunities+=common and all(pc.scores(row)['strict'] and pc.scores(row)['supported']
            and not row['physical']['endpoint']['predicates'][alt['goal']] for row,alt in ((a,b),(b,a)))
    return dict(registered=len(rows),unavailable=len(rows)-len(valid),executed=counts,
                pairs=pairs,equal_prefix=same,discriminating=opportunities,
                strict_rate=counts['strict']/len(rows) if len(valid)==len(rows) else None)


def report(estimates,rows):
    need(len(rows)==20 and len(estimates)==5,'missing result')
    for i,(entry,est) in enumerate(zip(load_receipt(),estimates,strict=True)):
        need(set(est)=={'init','frame_pin','prediction_pin','missing'} and i==est['init']
             and est['frame_pin']==sha(encode(entry['views'])) and re.fullmatch('[a-f0-9]{64}',est['prediction_pin'])
             and (est['missing'] is None or est['missing'] in REASONS),'wrong input')
    for (i,g),r in zip(pc.PLAN,rows,strict=True):
        if estimates[i]['missing'] is not None:
            need(r==dict(init=i,goal=g,key=key(pc.request(i,g)),missing=estimates[i]['missing']),'failure dropped')
        else:
            pc.check_row(i,g,r,key)
    count=sum('physical' in r for r in rows)
    summary=dict(vision_calls=len(estimates),policy_calls=0,action_receipts=count*14,cpu_replays=count,
                 all=group(rows),tool_dev=group(rows[4:8]),other_starts=group(rows[:4]+rows[8:]))
    return dict(protocol=PROTOCOL,tool=TOOL_PIN,sensors=SENSOR_PIN,privileged=False,selection='forced',
                estimates=estimates,rows=rows,summary=summary)


def run(root,source):
    root.mkdir(parents=True)
    need(configure(root)==prior()['stack'],'sim stack')
    roster=[key(pc.request(i,g)) for i,g in pc.PLAN]
    need(len(set(roster))==20 and not set(roster).intersection(pc.key(pc.request(*p)) for p in pc.PLAN),'duplicate')
    save(root/'plan.json',roster)
    estimates=[];rows=[]
    for i,entry in enumerate(load_receipt()):
        save(root/f'vision{i}.lock',sha(encode(entry)))
        prediction=infer(payload(source,entry))
        save(root/f'vision{i}.json',prediction)
        estimates.append(dict(init=i,frame_pin=sha(encode(entry['views'])),
                              prediction_pin=sha(encode(prediction)),missing=prediction.get('missing')))
        for k in range(4*i,4*i+4):
            _,g=pc.PLAN[k]
            if 'missing' in prediction:
                rows.append(dict(init=i,goal=g,key=roster[k],missing=prediction['missing']))
            else:
                rows.append(pc.run_one(root,k,targets=targets(prediction,g),make_key=key,runner=__file__))
    result=report(estimates,rows)
    save(root/'visual_controls.json',result)
    print('Complete audit',result['summary']['cpu_replays'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    for k in ('run','replay','verify'): mode.add_argument('--'+k,type=Path)
    parser.add_argument('--frames',type=Path)
    parser.add_argument('--index',type=int,choices=range(20))
    args=parser.parse_args()
    if args.verify:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=json.loads(raw)
        result=report(doc['estimates'],doc['rows'])
        need(encode(result)+b'\n'==raw,'report drift')
        print(sha(raw),result['summary'])
    elif args.replay:
        need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and args.index is not None,'CPU only replay')
        pc.run_one(args.replay,args.index,True,make_key=key,runner=__file__)
    else:
        need(args.frames is not None and os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU and fixtures required')
        run(args.run.resolve(),args.frames.resolve(strict=True))
