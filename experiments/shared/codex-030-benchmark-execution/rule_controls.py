"""08c. Frozen, post-hoc language controls on one gray background and seven distinct image pairs."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rulecheck as rules
from vla_diag_route import canonical, card, require, sha
from routing import QUESTIONS, TOOLS

PINS = {'2b':'01c8fc2f0b79565724b50c65763d04d8b8f120c208d70239ded1a65fd5e72d09',
        '8b':'e3ed1762ed3efa300fa10c0050f5db5946e4f4c064e192718ce9a4ad3e1d2fe3'}
QUESTIONS_SHA = '381849e965d8658789b59ed9bcd88091f17f2491fa48a7ea86c29e10fe58ef8f'
CONTROL = ('grip','hold_plate','hold_stove')
GRAY = sha(rules.GRAY)
SCHEMA = 'vla-diag-posthoc-hypotheses-v1'


def prior(size):
    raw = (HERE/f'route_{size}.json').read_bytes()
    require(sha(raw)==PINS[size] and sha(canonical(rules.questions()).encode())==QUESTIONS_SHA,'Pin mismatch')
    doc = json.loads(raw)
    card(doc)
    old,paths = {},{}
    for site,r in sorted(doc['pairs'].items()):
        if not site.endswith(('__clean','__slip')):
            continue
        rgb = r['online']['rgb']
        paths.setdefault(rgb,site)
        for c in r['calls']:
            if c['q'] not in CONTROL:
                continue
            k = (GRAY if c['gray'] else rgb,c['q'])
            value = [c[f] for f in ('q','input_sha','answer','reply_sha')]
            require(not c['mirror'] and old.setdefault(k,value)==value,'Ambiguous control')
    require(len(old)==24 and len(paths)==7 and GRAY not in paths,'Changed image diversity')
    return doc['workers']['vlm'],paths,old


def input_frames(root):
    _,paths,_ = prior('2b')
    require(prior('8b')[1]==paths,'Unmatched original images')
    frames = {GRAY:rules.GRAY}
    for rgb,key in sorted(paths.items()):
        file = root/key/'online'/'rgb.npy'
        require(file.is_file() and not file.is_symlink() and file.stat().st_size < 500000,'Invalid stored view')
        images = np.load(file,allow_pickle=False)
        require(images.shape==(2,256,256,3) and images.dtype==np.uint8 and sha(images.tobytes())==rgb,
                'Image pair changed')
        frames[rgb] = images.tobytes()
    return frames


def digest(x):
    return isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) is not None


def verify(doc,size):
    vlm,paths,old = prior(size)
    require(set(doc)=={'schema','vlm','questions_sha256','source_sha256','contexts'} and
            doc['schema']==SCHEMA and canonical(doc['vlm'])==canonical(vlm) and
            doc['questions_sha256']==QUESTIONS_SHA and doc['source_sha256']==PINS[size],'Unexpected protocol')
    require(set(doc['contexts'])=={GRAY,*paths},'Background mismatch')
    answers,inputs = {},set()
    cells = rules.grid()
    for rgb,record in doc['contexts'].items():
        require(set(record)=={'controls','attempts'} and record['controls']==[old[rgb,k] for k in CONTROL],
                'Failed 08b3 anchor')
        require([a[0] for a in record['attempts']]==sorted(cells),'Question order or grid drift')
        replies = answers[rgb] = []
        for uid,request,answer,response in record['attempts']:
            require(digest(request) and request not in inputs and digest(response),'Invalid receipt')
            inputs.add(request)
            if rgb==GRAY:
                require(sha(rules.packet(cells[uid][-1]))==request,'Gray prompt drift')
            require(answer in (*TOOLS,'REJECT') and (response==sha(answer.encode()) if answer in TOOLS
                    else response not in {sha(x.encode()) for x in TOOLS}), 'Invalid answer')
            replies.append(dict(id=uid,answer=answer))
    require(len(inputs)==128,'Deduplication failure')
    return dict(variant=size,revision=vlm['revision'],controls=24,physical_runs=0,
                gray=rules.summarize([answers[GRAY]]),stored_rgb=rules.summarize([answers[r] for r in sorted(paths)]))


def compare(left,right):
    reports = [verify(d,size) for d,size in zip((left,right),PINS,strict=True)]
    for rgb in left['contexts']:
        a,b = (doc['contexts'][rgb]['attempts'] for doc in (left,right))
        require([r[:2] for r in a]==[r[:2] for r in b], 'Unmatched prompt or private images')
    return reports


def collect(query,vlm,size,frames,attest):
    expected,paths,old = prior(size)
    require(canonical(vlm)==canonical(expected) and set(frames)=={GRAY,*paths},'Runtime or scenes changed')
    contexts = {}
    cells = rules.grid()
    for i,rgb in enumerate([GRAY,*sorted(paths)]):
        attest()
        images = frames[rgb]
        require(sha(images)==rgb,'Background changed')
        def ask(uid,msg,legal):
            payload = rules.packet(msg,images)
            text = query(payload)['text']
            require(type(text) is str and text==text.strip(),'Unexpected worker encoding')
            return [uid,sha(payload),text if text in legal else 'REJECT',sha(text.encode())]
        controls = [ask(q,QUESTIONS[q],('YES','NO') if q=='grip' else TOOLS) for q in CONTROL]
        require(controls==[old[rgb,q] for q in CONTROL],'Unmatched real-call control')
        attempts = [ask(uid,cells[uid][-1],TOOLS) for uid in sorted(cells)]
        contexts[rgb] = dict(controls=controls,attempts=attempts)
        print('VERIFIED_CONTEXT',size,i,flush=True)
    attest()
    result = dict(schema=SCHEMA,vlm=vlm,source_sha256=PINS[size],questions_sha256=QUESTIONS_SHA,contexts=contexts)
    verify(result,size)
    return result


@contextmanager
def device(gpu):
    import fcntl
    from route_split import idle, smi
    require(__debug__ and gpu==1,'Use the original upper device')
    fd = os.open(f'/tmp/vla-diag-{os.getuid()}-gpu{gpu}.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        idle(gpu)
        require(smi('-i',str(gpu),'--query-gpu=name,driver_version','--format=csv,noheader') ==
                'NVIDIA GeForce RTX 5090, 595.58.03','Hardware drift')
        yield
    finally:
        os.close(fd)


def run(args):
    from route_split import upper, smi
    require(not args.out.exists() and shutil.disk_usage(args.out.parent).free>=100*(1<<30),'Output or space')
    frames = input_frames(args.images)
    with device(args.gpu), upper(args.gpu,args.python,args.size,args.checkpoint) as agent:
        def attest():
            pids = smi('-i',str(args.gpu),'--query-compute-apps=pid','--format=csv,noheader')
            require(pids==str(agent.proc.pid),'Unexpected occupancy')
        doc = collect(agent.query,agent.info,args.size,frames,attest)
    with args.out.open('x',encoding='utf8',newline='\n') as f:
        f.write(canonical(doc)+'\n')
    print('AUDITED',args.size,sha(args.out.read_bytes()),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    p = sub.add_parser('run')
    p.add_argument('--gpu',required=True,type=int)
    p.add_argument('--size',required=True,choices=PINS)
    for name in ('checkpoint','images','out','python'):
        p.add_argument('--'+name,required=True,type=Path)
    p = sub.add_parser('verify')
    p.add_argument('--folder',type=Path,default=HERE)
    args = parser.parse_args()
    if args.command=='run':
        run(args)
    else:
        docs = [json.loads((args.folder/f'rules_{size}.json').read_bytes()) for size in PINS]
        print(json.dumps(compare(*docs),sort_keys=True,indent=2,allow_nan=False))
