"""Recount paired camera images without inferring lamp visibility from a predicate or a display flag."""
import argparse
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-210-rua-dial-visibility'))
import card210 as old
import render210 as render
from card210 import TICKS, lamp, encode, need, read, save, sha

SCHEMA = 'rua-signed-indicator-v2'
VALUES = (-1.,0.,1.,2.)


def plan():
    old.rejection()
    return dict(schema=SCHEMA,roster=render.PLAN,first=old.REJECTION,original=render.FIRST,
                values=list(VALUES),pilot=[1,2],rest=list(range(3,12)))


def locked():
    d = read(HERE/'plan.json')
    need(encode(d)==encode(plan()),'signed display plan drift')
    return sha(encode(d))


def check(i,row,raw=None):
    old.check_capture(i,row,raw)
    if i==0:
        need(sha(encode(row))==old.REJECTION and (raw is None or sha(raw)==render.FIRST),'wrong old read')
    for f in row['frames']:
        need(f['alpha'] in VALUES,'unregistered raw display value')


def select(rows):
    """Keep one shared start and one shared active prefix, not one of every identical pixel array."""
    seen = set()
    for i,row in enumerate(rows):
        check(i,row)
        for f in row['frames']:
            t = f['tick']
            if t==0:
                need(f==rows[i-i%3]['frames'][0],'changed start frame')
            if t==280 and i%3==2:
                need(f==rows[i-1]['frames'][1],'changed active prefix')
            shared = (t==0 and i%3!=0) or (t==280 and i%3==2)
            for camera,v in sorted(f['views'].items()):
                contents = (camera,*v['rgb'][:2])
                yield i,f,camera,v['pixels'],not shared,contents not in seen
                seen.add(contents)


def counts(items):
    groups = defaultdict(list)
    for i,f,camera,pixels,_,_ in items:
        flag = 'positive' if f['alpha']>0 else 'nonpositive'
        raw = 'raw:'+str(f['alpha'])
        truth = 'truth:'+f['truth']
        for label in ['all',camera,flag,raw,truth,'tick:'+str(f['tick']),camera+':'+flag,camera+':'+truth]:
            groups[label].append(pixels)
    return {k:dict(n=len(xs),changed=sum(x>0 for x in xs),pixels=sum(xs),minimum=min(xs),maximum=max(xs))
            for k,xs in sorted(groups.items())}


def report(rows,pilot=False):
    need(len(rows)==(3 if pilot else 12),'missing or extra views')
    items = list(select(rows))
    unique = [item for item in items if item[4]]
    distinct = [item for item in items if item[5]]
    need(len(items)==len(rows)*6 and len(unique)==len(rows)*4,'not the prescribed prefix panel')
    mismatches = [[i,f['tick']] for i,d in enumerate(rows) for f in d['frames']
                  if (f['alpha']>0)!=(f['truth']=='1')]
    return dict(schema=SCHEMA,plan=locked(),pilot=pilot,archive=sha(encode(rows)),controls=len(rows),
                reused_reads=1,policy_calls=0,new_motions=0,flag_vs_on_mismatch=mismatches,
                all_views=counts(items),by_prefix=counts(unique),distinct_camera_rgb=len(distinct))


def verify(write=False,archive=None):
    rows = [old.rejection(archive)]+read(HERE/'pilot.json')
    report(rows,True)
    pilot = not (HERE/'rest.json').exists()
    if not pilot:
        rows.extend(read(HERE/'rest.json'))
    if archive is not None:
        for i,row in enumerate(rows[1:],1):
            check(i,row,(archive/f'{i}.rgb').read_bytes())
    result = report(rows,pilot)
    target = HERE/'card.json'
    if pilot:
        need(not write and not target.exists(),'not a complete panel')
    else:
        if write:
            need(archive is not None,'all bytes required to seal')
            save(target,result)
        need(encode(result)==encode(read(target)),'changed camera totals')
    return result


def display(result):
    print('211 | archived controls',result['controls'],'| distinct camera RGB',result['distinct_camera_rgb'],
          '| mismatch',result['flag_vs_on_mismatch'])
    for k in ('all_views','by_prefix'):
        print(k,{label:r for label,r in result[k].items() if label in ('all',*lamp.CAMERAS)
                 or label.startswith('raw:') or label.endswith(('positive','nonpositive'))})


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--archive',type=Path)
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',plan())
        print(locked())
    else:
        result = verify(args.write,args.archive)
        display(result)
        print('card',sha(encode(result)),'archive',result['archive'])
