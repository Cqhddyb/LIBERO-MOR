"""Export authorized paired RGB only, and audit delivery bytes without invoking a model."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-283-rua-visual-tool-binding'),str(HERE.parents[2]/'scripts')]
import tools283 as t
import vla_diag_rua_frame_archive as frames
from tools283 import pin,sha,dump,require


def plans():
    parts = t.exam.panels()
    import audit282 as exchanged
    _,entries = exchanged.base.inputs()
    jobs = exchanged.identities(entries)
    rows = exchanged.read(exchanged.HERE/'pilot.json.gz')+exchanged.read(exchanged.HERE/'rest.json.gz')
    info = {q['key']:dict(reset=v['reset'],scene=v['scene'],seed=v['seed']) for q,v in entries}
    for j,row in zip(jobs,rows,strict=True):
        require(row['ticket']['key']==j['key'] and j['key'] not in info,'different layout order')
        info[j['key']] = dict(reset=pin(row['physical']),scene=j['scene'],seed=j['seed'])
    result = {}
    for phase,(plan,refs) in parts.items():
        images = []
        for i in range(0,len(refs),4):
            group = refs[i:i+4]
            for side in (0,1):
                first = group[0]
                source = first['keys'][side]
                rgb = first['rgb'][side]
                require(all(info[r['keys'][side]]==info[source] and r['rgb'][side]==rgb for r in group),
                        'layout is not identical across four intentions')
                images.append(dict(info[source],slot=first['slot'],source=source,layout=side,rgb=rgb,
                                   image=frames.frame_id(rgb)))
        frames.validate(images)
        require({d['image']:d['rgb'] for d in images}==t.expected(plan),'different routing images')
        result[phase] = dict(phase=phase,origin=pin(plan),frames=images)
    return result


def read_npz(roots,row):
    import numpy as np
    file = roots[row['layout']]/row['source']/'private.npz'
    require(file.resolve(strict=True)==file and file.is_file(),'missing or indirect image')
    with np.load(file,allow_pickle=False) as z:
        keys = ('agentview_color','robot0_eye_in_hand_color')
        require(all(z.files.count(k)==1 for k in keys),'ambiguous camera')
        views = tuple(z[k] for k in keys)
        require(all(v.dtype==np.uint8 and v.shape==(256,256,3) for v in views),'raw RGB required')
        return tuple(v.tobytes(order='C') for v in views)


def exercise(items,images):
    results = {}
    for first in (0,1):
        for failure in (False,True):
            key = ('seed' if failure else 'reset')+str(first)
            actual = frames.replay(items,images,first,inject=failure)
            require(actual==frames.expected(items,first,inject=failure),'unexpected cache outcomes')
            results[key] = actual
    return results


def verify(spec,archive):
    items = spec['frames']
    # Use 283's actual loader, with a single source reference per image only.
    plan = dict(requests=[dict(images=f['rgb'],source=[f['layout'],f['source']]) for f in items])
    images = t.load_images(plan,archive)
    trials = exercise(items,images)
    require(len(images)==len(items),'incorrect read count')
    return dict(schema='paired-visual-deliveries-v1',plan=pin(spec),file=sha(archive.read_bytes()),
                bytes=archive.stat().st_size,entries=len(images),raw_bytes=sum(map(len,images.values())),trials=trials)


def export(spec,roots,archive):
    require(not archive.exists() and not archive.is_symlink() and archive.suffix=='.zip','fresh ZIP required')
    require(len(roots)==2 and roots[0]!=roots[1] and all(v.is_dir() for v in roots),'need two capture directories')
    frames.pack(spec['frames'],lambda f:read_npz(roots,f),archive)
    return verify(spec,archive)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['plan','check','pack'])
    p.add_argument('part',choices=['dev','transfer'])
    p.add_argument('--archive',type=Path)
    p.add_argument('--roots',nargs=2,type=Path)
    p.add_argument('--permit')
    args = p.parse_args()
    if args.permit:
        doc = json.loads(gzip.decompress(sys.stdin.buffer.read()))
        require(pin(doc)==args.permit and doc['phase']==args.part,'wrong request plan')
    else:
        doc = plans()[args.part]
    if args.action=='plan':
        result = doc
    elif args.action=='check':
        result = verify(doc,args.archive)
    else:
        result = export(doc,[p.resolve(strict=True) for p in args.roots],args.archive)
    print(dump(result).decode())
