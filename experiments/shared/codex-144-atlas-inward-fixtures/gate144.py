"""Change only cabinet yaw. Retain both the original screen and stricter handle checks."""
from __future__ import annotations

import argparse
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-143-atlas-fixture-quartets'))
import gate143 as g
from gate143 import art,encode,need,read,save,sha

REFERENCE = '33d75c3a0b8f196987dbc6e6364b350b5970900117e421683a1d7c0368dc0c2a'
VERSION = 'atlas-inward-fixtures-v1'
OLD = '-1.570796326795 -1.570796326795'
ENTITIES = ('bystander','cabinet','robot','stove')
PAIRS = {'-'.join(x) for x in combinations(ENTITIES,2)}


class Inward(art.Start):
    @property
    def source(self):
        return art.Start(self.scene,self.layout,self.opened,self.knob_on)

    @property
    def id(self):
        return self.source.id.replace(art.VERSION,VERSION,1)

    @property
    def side(self):
        return 1 if art.LAYOUTS[self.layout][0][1]>0 else -1

    @property
    def yaw(self):
        angle = '0.000000000000' if self.side==1 else '3.141592653590'
        return angle+' '+angle

    def physical(self):
        old = super().physical()
        need(old.count(OLD)==1,'unknown cabinet rotation')
        return old.replace(OLD,self.yaw)

    def compile(self,actions):
        m,text = super().compile(actions)
        prev,old = self.source.compile(actions)
        m.update(schema=VERSION,seed=prev['seed'])
        need(old.replace(OLD,self.yaw)==text and m['bddl_sha256']!=prev['bddl_sha256'] and
             m['instruction']==prev['instruction'] and m['predicates']==prev['predicates'],'unpaired request')
        return m,text


@lru_cache(None)
def original():
    doc = g.verify(g.HERE/'admission.json')
    need(sha(encode(doc))==REFERENCE,'changed baseline')
    return doc


def panels():
    return tuple((Inward(s.scene,s.layout,s.opened,s.knob_on),pair) for s,pair in g.panels())


def schedule():
    original()
    old = g.locked()
    jobs = []
    for i,(s,pair) in enumerate(panels()):
        for action in g.requests(pair):
            k = len(jobs)
            meta,_ = s.compile(action)
            before = old['jobs'][k]
            need(before['seed']==meta['seed'] and before['start_id']==s.source.id and
                 before['instruction']==meta['instruction'] and before['actions']==meta['actions'],'crossed assignment')
            jobs.append(dict(slot=k,group=i,reference=before['request_id'],**{key:meta[key] for key in
                ('start_id','request_id','actions','instruction','seed','physical_sha256','bddl_sha256')}))
    keys = {r['request_id'] for r in jobs}
    need(len(keys)==48 and not keys.intersection(r['request_id'] for r in old['jobs']),'request overlap')
    return dict(version=VERSION,reference=REFERENCE,fixtures=g.EXTRA,budget=g.BUDGET,jobs=jobs)


def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'roster drift')
    return plan


def owners(env,s):
    m,e = env.sim.model._model,env.env
    roots = {m.body(e.fixtures_dict[s.scene.cabinet+'_1'].root_body).id:'cabinet',
             m.body(e.fixtures_dict['flat_stove_1'].root_body).id:'stove',
             m.body(e.robots[0].robot_model.root_body).id:'robot',
             e.obj_body_id[s.scene.bystander+'_1']:'bystander'}
    need(len(roots)==4 and min(roots)>0,'ambiguous root')
    labels = ['']*m.nbody
    for i in range(1,m.nbody):
        labels[i] = roots.get(i,labels[m.body_parentid[i]])
    return labels


def geometry(env,s,addresses):
    m,d = env.sim.model._model,env.sim.data._data
    labels = owners(env,s)
    touch = set()
    for a,b in d.contact.geom[:d.ncon]:
        u,v = labels[m.geom_bodyid[a]],labels[m.geom_bodyid[b]]
        if u and v and u!=v:
            touch.add('-'.join(sorted((u,v))))
    axes = [d.xaxis[np.flatnonzero(m.jnt_qposadr==q).item()].tolist() for q in addresses[:3]]
    return dict(axes=axes,contacts=sorted(touch))


def handle_pixels(env,s,row):
    import mujoco as mj
    m = env.sim.model._model
    mask = env.sim.render(width=256,height=256,camera_name='agentview',segmentation=True)
    need(mask.shape==(256,256,2),'segmentation')
    ids = mask[:,:,1][mask[:,:,0]==int(mj.mjtObj.mjOBJ_GEOM)]
    addresses = row['state']['joints']
    need(len(ids) and ids.min()>=0 and ids.max()<m.ngeom and
         g.visible(m,m.geom_bodyid[ids],addresses)==row['view']['pixels'],'unstable segmentation')
    counts = []
    for level,address in zip(art.LEVELS,addresses[:3],strict=True):
        body = m.jnt_bodyid[np.flatnonzero(m.jnt_qposadr==address).item()]
        suffix = s.scene.cabinet+'_'+level+'_handle_vis'
        found = [i for i in range(m.ngeom) if m.geom_bodyid[i]==body and m.geom_group[i]==1 and
                 m.geom_type[i]==int(mj.mjtGeom.mjGEOM_MESH) and m.geom_dataid[i]>=0 and
                 (m.mesh(int(m.geom_dataid[i])).name or '').endswith(suffix)]
        need(len(found)==1,'missing or ambiguous handle mesh')
        counts.append(int(np.count_nonzero(ids==found[0])))
    return counts


def reset(s,actions,folder,egl,*,existing=False):
    env,row = g.reset(s,actions,folder,egl,existing=existing)
    try:
        row['geometry'] = geometry(env,s,row['state']['joints'])
        if egl is not None:
            row['handles'] = handle_pixels(env,s,row)
        return env,row
    except BaseException:
        env.close()
        raise


def project(index,row):
    s,pair = panels()[index]
    egl = 'view' in row
    geom = row['geometry']
    need(set(row)==({'state','geometry','handles','view'} if egl else {'state','geometry'}) and
         set(geom)=={'axes','contacts'} and geom['contacts']==sorted(set(geom['contacts'])) and
         set(geom['contacts'])<=PAIRS,'geometry receipt')
    axes = np.asarray(geom['axes'])
    need(axes.shape==(3,3) and axes.dtype.kind=='f' and np.allclose(axes,[0,s.side,0],rtol=0,atol=1e-8),
         'sliding axis differs from command')
    if egl:
        handles = row['handles']
        need(len(handles)==3 and all(type(v) is int and 0<=v<=p for v,p in
            zip(handles,row['view']['pixels'][:3],strict=True)),'handle exceeds drawer')
    return {k:v for k,v in row.items() if k in ('state','view')}


def controls(i,cpu):
    return dict(cpu,handover=[project(i,row) for row in cpu['handover']])


def cpu_failures(i,cpu):
    failures = g.cpu_failures(i,controls(i,cpu),panel=panels()[i])
    need(len({encode(r['geometry']) for r in cpu['handover']})==1,'initial contacts changed across requests')
    return failures


def reasons(i,cpu,gpu):
    cpu_failures(i,cpu)
    rendered = None if gpu is None else [project(i,row) for row in gpu]
    return g.reasons(i,controls(i,cpu),rendered,panel=panels()[i])


def compare(i,proof):
    need(set(proof)=={'cpu','gpu'},'wrong fields')
    cpu,gpu = proof['cpu'],proof['gpu']
    why = reasons(i,cpu,gpu)
    before = original()['rows'][i]
    state = cpu['handover'][0]['state']
    previous = before['cpu']['handover'][0]['state']
    need(state['fixtures']!=previous['fixtures'],'cabinet pose did not change')
    drawer = panels()[i][1][0]
    j = art.axis(drawer)
    old = before['gpu'][0]['view']['pixels'][j]
    extra = []
    new = handle = None
    if gpu is not None:
        new = gpu[0]['view']['pixels'][j]
        handle = gpu[0]['handles'][j]
        need(all(x['geometry']==y['geometry'] for x,y in zip(gpu,cpu['handover'],strict=True)),
             'different initial geometry on EGL')
        if any(x['handles']!=gpu[0]['handles'] for x in gpu):
            extra.append('handle_mismatch')
        if not handle:
            extra.append('invisible_handle')
    if cpu['handover'][0]['geometry']['contacts']:
        extra.append('initial_contact')
    return dict(group=i,drawer=drawer,previous=old,current=new,handle=handle,
                same_q0=state['q0']==previous['q0'],common_rejections=why,additional=extra)


def visibility(rows):
    known = [r for r in rows if r['current'] is not None]
    return dict(n=len(rows),unknown=len(rows)-len(known),before=sum(r['previous']>0 for r in rows),
                now_observed=sum(r['current']>0 for r in known),gained=sum(r['previous']==0<r['current'] for r in known),
                lost=sum(r['current']==0<r['previous'] for r in known),handles=sum(r['handle']>0 for r in known))


def report(rows,*,pilot=False):
    need(len(rows)==(1 if pilot else 12),'incomplete panel')
    pairs = [compare(i,p) for i,p in enumerate(rows)]
    common = [r['group'] for r in pairs if not r['common_rejections']]
    selected = [i for i in common if not pairs[i]['additional']]
    return dict(plan=sha(encode(locked())),reference=REFERENCE,policy_calls=0,common=common,groups=selected,
        rejected={str(r['group']):r['common_rejections']+r['additional'] for r in pairs if r['group'] not in selected},
        visibility={op:visibility([r for r in pairs if r['drawer'].startswith(op+'_')]) for op in ('open','close')},
        pairs=pairs,rows=rows)


def verify(path,*,pilot=False):
    doc = read(path)
    need(encode(doc)==encode(report(doc['rows'],pilot=pilot)),'changed gate evidence')
    if not pilot:
        need(doc['rows'][0]==verify(HERE/'pilot.json',pilot=True)['rows'][0],'pilot substitution')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--freeze',action='store_true')
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--phase',choices=('pilot','rest'),default='rest')
    ap.add_argument('--pin')
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',schedule())
        print(sha(encode(locked())))
    elif args.run:
        g.measure(args.run.resolve(),args.phase,args.gpu,args.pin,study=sys.modules[__name__])
    else:
        doc = verify(args.verify,pilot=args.phase=='pilot')
        print(sha(encode(doc)),doc['visibility'],doc['groups'],doc['rejected'])
