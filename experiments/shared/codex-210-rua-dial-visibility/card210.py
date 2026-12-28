"""Verify only the signed complete control triples. No simulation, deployment or inference here."""
import argparse
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-209-atlas-matched-dial'))
import card209 as b
from card209 import audit as a, ARMS, encode, need, read, save, sha
import vla_diag_rua_lamp as lamp

VERSION = 'rua-native-indicator-visibility-v1'
TICKS = (0,280,560)


@lru_cache(None)
def sources():
    sources = []
    for module,year,compile_task in ((a,208,a.p.compile_task),(b,209,b.task)):
        doc = read(module.HERE/'stopped.json')
        result = module.stopped(doc)
        need(result['full_score'] is None and len(doc['complete'])==2,'source panel drift')
        for i,row in enumerate(doc['complete']):
            job,text = compile_task(i)
            need(job['room'] in ('main','kitchen') and job['bddl']==row['bddl'],'unpaired or unknown source')
            for arm in ARMS:
                d = row['arms'][arm]
                meta = dict(study=year,group=len(sources)//3,slot=len(sources),arm=arm,room=job['room'],
                            bddl=job['bddl'],key=d['key'],motion=d['replay'],start=row['reset']['end'])
                sources.append((meta,job,text,row['reset'],d['motion']))
    need(len({m['key'] for m,*_ in sources})==12,'duplicate control')
    return tuple(sources)


def roster():
    return dict(schema=VERSION,archives=[a.STOPPED,b.STOPPED],ticks=list(TICKS),profiles=list(lamp.PROFILES),
                camera=list(lamp.CAMERAS),site=lamp.SITE,slots=[m for m,*_ in sources()])


def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc)==encode(roster()),'changed panel')
    return sha(encode(doc))


def check_capture(i,doc,raw=None):
    """Validate evidence shared by display contracts, before interpreting the display field."""
    need(type(i) is int and 0<=i<12,'unknown archive slot')
    meta,job,_,_,motion = sources()[i]
    need(set(doc)=={'source','frames','replay'} and doc['source']==meta and doc['replay']==meta['motion'] and
         type(doc['frames']) is list and len(doc['frames'])==3,'wrong physical replay')
    buf = None if raw is None else np.frombuffer(raw,dtype=np.uint8).reshape(3,2,3,256,256,3)
    for j,(t,f) in enumerate(zip(TICKS,doc['frames'],strict=True)):
        truth = job['initial'] if t==0 else motion['events']['truth'][t-1]
        need(type(f) is dict and set(f)=={'tick','truth','alpha','views'},'frame fields')
        need(type(f['tick']) is int and f['tick']==t,'frame tick')
        need(type(f['truth']) is str and f['truth']==truth,'frame predicate')
        need(type(f['alpha']) is float,'frame alpha type')
        need(type(f['views']) is dict and set(f['views'])==set(lamp.CAMERAS),'frame cameras')
        for k,c in enumerate(lamp.CAMERAS):
            v = f['views'][c]
            ids,n = v['rgb'],v['pixels']
            need(set(v)=={'rgb','pixels'} and type(ids) is list and len(ids)==3 and all(map(a.g.digest,ids))
                 and ids[0]==ids[2] and type(n) is int and 0<=n<=256**2 and (n==0)==(ids[0]==ids[1]),
                 'camera comparison drift')
            if buf is not None:
                need(lamp.compare(*buf[j,k])==v,'wrong raw images')


def check(i,doc,raw=None):
    check_capture(i,doc,raw)
    for t,f in zip(TICKS,doc['frames'],strict=True):
        need(0<=f['alpha']<=1,f'frame alpha outside [0,1] at {t}: {f["alpha"]!r}')


def report(rows,pilot=False):
    marker = locked()
    need(len(rows)==(3 if pilot else 12),'incomplete capture')
    stats = defaultdict(list)
    unique = set()
    mismatch = []
    for i,d in enumerate(rows):
        check(i,d)
        if i%3:
            need(d['frames'][0]==rows[i-i%3]['frames'][0],'changed initial view')
        if i%3==2:
            need(d['frames'][1]==rows[i-1]['frames'][1],'changed shared hand-back')
        for f in d['frames']:
            alpha = 'lit' if f['alpha']>0 else 'unlit'
            if (alpha=='lit')!=(f['truth']=='1'):
                mismatch.append([i,f['tick']])
            for camera,v in f['views'].items():
                unique.add((camera,*v['rgb'][:2]))
                for label in ('all',camera,alpha,'truth:'+f['truth'],'tick:'+str(f['tick']),camera+':'+alpha):
                    stats[label].append(v['pixels'])
    counts = {k:dict(n=len(x),changed=sum(bool(v) for v in x),pixels=sum(x),minimum=min(x),maximum=max(x))
              for k,x in sorted(stats.items())}
    return dict(schema=VERSION,plan=marker,archive=sha(encode(rows)),pilot=pilot,controls=len(rows),
                frames=3*len(rows),view_pairs=6*len(rows),distinct_rgb_comparisons=len(unique),
                prefix_deduplicated_view_pairs=2*6*(len(rows)//3),alpha_vs_on_mismatch=mismatch,
                subtotals=counts,policy_calls=0,new_branches=0)


REJECTION = '13405f36efeb8cdb4b0fb0c6d97c02c6211b07adc0539f132c230e9251100089'


def rejection(archive=None):
    from render210 import FIRST, PLAN
    doc = read(HERE/'rejected.json')
    need(sha(encode(doc))==REJECTION and locked()==PLAN and not any((HERE/q).exists() for q in
         ('pilot.json','rest.json','card.json')),'rejected read was changed or counted')
    try:
        check(0,doc)
    except ValueError as error:
        need(str(error)=='frame alpha outside [0,1] at 0: -1.0','different reason for rejection')
    else:
        raise ValueError('the original gate must reject this read')
    if archive is not None:
        raw = (archive/'first-source.rgb').read_bytes()
        need(sha(raw)==FIRST,'changed bytes of first read')
        buf = np.frombuffer(raw,dtype=np.uint8).reshape(3,2,3,256,256,3)
        for f,images in zip(doc['frames'],buf,strict=True):
            for c,pics in zip(lamp.CAMERAS,images,strict=True):
                need(lamp.compare(*pics)==f['views'][c],'changed diagnostic images')
    return doc


def verify(write=False,archive=None):
    rows = read(HERE/'pilot.json')
    report(rows,True)
    pilot = not (HERE/'rest.json').exists()
    if not pilot:
        rows.extend(read(HERE/'rest.json'))
    if archive:
        for i,r in enumerate(rows):
            check(i,r,(archive/f'{i}.rgb').read_bytes())
    doc = report(rows,pilot)
    target = HERE/'card.json'
    if pilot:
        need(not write and not target.exists(),'pilot only')
    else:
        if write:
            need(archive is not None,'raw verification required')
            save(target,doc)
        need(encode(doc)==encode(read(target)),'changed card')
    return doc


def display(doc):
    print('210 | archived controls',doc['controls'],'| distinct comparisons',doc['distinct_rgb_comparisons'],
          '| mismatched lamp flag',doc['alpha_vs_on_mismatch'])
    for camera in lamp.CAMERAS:
        print(camera,doc['subtotals'][camera])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--archive',type=Path)
    args = ap.parse_args()
    if (HERE/'rejected.json').exists():
        need(not args.freeze and not args.write,'pilot closed')
        record = rejection(args.archive)
        print('210 | first read rejected | confirmed raw values',[f['alpha'] for f in record['frames']],
              '| no visibility score')
    elif args.freeze:
        save(HERE/'plan.json',roster())
        print(locked())
    else:
        result = verify(args.write,args.archive)
        print(sha(encode(result)),result['archive'])
        display(result)
