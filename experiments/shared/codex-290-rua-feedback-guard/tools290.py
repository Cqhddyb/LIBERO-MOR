"""Local RUA hand-back kit: verify the sealed benchmark, connect a worker, or use your own panel."""
import argparse
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import exam290 as exam
from exam290 import api,e,frames,require,pin,sha,dump,read
import tools283 as adapter
import vla_diag_rua_feedback_score as score
from recount290 import recount


def verified(phase):
    summary = frames.card()
    require(pin(summary)==pin(read(frames.HERE/'card.json')),'different frame archive')
    spec = exam.plan(phase)
    items = frames.panel(phase)[1]
    return spec,items


def report():
    doc = dict(protocol=pin(exam.protocol()),frames=pin(frames.card()),online_retries=0)
    for phase in ('dev','transfer'):
        spec,items = verified(phase)
        locked,logs,answers = exam.matched(phase)
        require(pin(locked)==pin(spec),'changed question panel')
        result = dict(plan=pin(spec),images=len(adapter.expected(spec)))
        for peer,log in logs.items():
            card = score.score(items,answers[peer])
            recount(items,log,card)
            result[peer] = dict(log=pin(log),timing=e.prior.meters(log),card=card)
        doc[phase] = result
    return doc


def verify():
    doc = report()
    require(pin(doc)==pin(read(HERE/'card.json')),'changed decision report')
    return doc


def parse(path):
    return json.loads(path.read_bytes(),object_pairs_hook=adapter.strict_object)


def private(data):
    """Independent own-data profile. Never place the host manifest in the participant prompt."""
    require(set(data)=={'schema','starts'} and data['schema']=='own-handback-v1' and
            type(data['starts']) is list and data['starts'],'empty or unregistered profile')
    items,seen = [],set()
    def pair(v):
        require(type(v) is list and len(v)==2 and all(frames.frame.digest(k) for k in v) and
                v[0]!=v[1] and api.v.GRAY not in v,'wrong view commitments')
        return v
    for i,s in enumerate(data['starts']):
        require(set(s)=={'reset','reset_rgb','objects','traces'} and frames.frame.digest(s['reset'])
                and s['reset'] not in seen and type(s['objects']) is list and len(s['objects'])==2 and s['objects'][0]!=s['objects'][1] and
                all(re.fullmatch('[a-z][a-z0-9 -]{0,59}',v) for v in s['objects']) and
                set(s['traces'])==set(api.GOALS),'wrong or duplicate start')
        seen.add(s['reset'])
        a,b = s['objects']
        for g in api.GOALS:
            r = s['traces'][g]
            require(set(r)=={'reset','commands','before_release','fresh','atoms','fingers'} and
                    r['reset']==s['reset'] and frames.frame.digest(r['commands']) and r['commands'] not in seen and
                    set(r['fingers'])=={'first','second','tray','basket','bystander'},'unmatched tape')
            seen.add(r['commands'])
            target,other = ('wooden tray','basket') if g=='ap-br' else ('basket','wooden tray')
            instruction = f'put the {a} in the {target} and the {b} in the {other}'
            ref = dict(slot=i,goal=g,scene=s['reset'],instruction=instruction,
                       rgb=[None,pair(s['reset_rgb'])],keys=[None,s['reset']])
            values = [dict(tick=k,capture=pin([r['commands'],k]),rgb=pair(r[u]))
                      for k,u in [(220,'before_release'),(280,'fresh')]]
            streams = dict(atoms=r['atoms'],fingers=r['fingers'])
            score.window.first(g,streams)
            items.append((ref,dict(views=values),streams))
    requests,_ = api.design(items)
    return dict(protocol=pin(exam.protocol()),phase='own',roster=pin(data),requests=requests),items


def synthetic():
    """No model, factual image or benchmark answer in the fixture."""
    images = {}
    def camera(value):
        left,right = [bytes([v])*api.v.SIZE for v in (value,value+1)]
        pair = [sha(left),sha(right)]
        images[adapter.image_key(pair)] = left+right
        return pair
    reset = pin('fixture only')
    s = dict(reset=reset,reset_rgb=camera(10),objects=['cup','bowl'],traces={})
    for i,g in enumerate(api.GOALS):
        atoms = {k:'0'*560 for k in ('ap','ar','bp','br')}
        atoms[g[:2]] = '0'*270+'3'*290
        atoms[g[-2:]] = '0'*550+'3'*10
        s['traces'][g] = dict(reset=reset,commands=pin(['synthetic',i]),before_release=camera(20+10*i),
                              fresh=camera(50+10*i),atoms=atoms,
                              fingers=dict.fromkeys(('first','second','tray','basket','bystander'),'0'*560))
    return dict(schema='own-handback-v1',starts=[s]),images


def smoke():
    """Exercise the real JSONL pipes with a bundled constant worker in temporary storage."""
    from tempfile import TemporaryDirectory
    worker = e.prior.HERE/'example283.py'
    profile = sha(worker.read_bytes().replace(b'\r\n',b'\n'))
    require(profile=='2822b37bb39c37666eede8a24b4e2a9da4c1e956793567f4e8d30f44877b8cd4','changed synthetic worker')
    with TemporaryDirectory() as temp:
        root = Path(temp)
        example(root/'demo')
        spec,items = private(parse(root/'demo'/'host.json'))
        seal = run(spec,profile,root/'demo'/'times.zip',root/'out',[sys.executable,'-B','-I','-S',str(worker)])
        result = grade(spec,items,profile,parse(root/'out'/'answers.json'),seal)['decision']
        require((result['queries'],result['references'])==(20,24) and
                result['correct_under_both_menus']['fresh']['instruction']==0,'unexpected fixture grade')
        print('PASS: synthetic views, 20 questions, 24 references, 0 paired hits. No model or benchmark score.')


def example(folder):
    data,images = synthetic()
    spec,_ = private(data)
    folder.mkdir()
    adapter.save(folder/'host.json',data)
    path = folder/'times.zip'
    with ZipFile(path,'x') as z:
        for k,v in sorted(images.items()):
            z.writestr(k,v)
    require(adapter.load_images(spec,path)==images,'synthetic archive mismatch')
    print('Synthetic inputs only. Host manifest digest:',pin(data))


def run(spec,participant,archive,out,argv):
    require(argv and not out.exists(),'trusted worker and unused result folder required')
    images = adapter.load_images(spec,archive)
    return adapter.run(spec,participant,images,out,argv,180)


def grade(spec,items,participant,doc,seal):
    require(pin(doc)==seal and e.prior.host.valid(seal),'answer seal mismatch')
    if spec['phase']=='own':
        require(spec['protocol']==pin(exam.protocol()),'changed evaluation protocol')
    require(pin(spec['requests'])==pin(api.design(items)[0]),'changed input manifest')
    answers = adapter.check_receipt(spec,participant,doc)
    return dict(panel=spec['phase'],roster=spec['roster'],participant=participant,answers=seal,
                decision=score.score(items,answers),host_wait_ns=sum(q['wait_ns'] for q in doc['events']),
                checkpoint_authenticated=False,independent_benchmark_run=False)


def brief(output):
    print('Transfer | identical instruction, both outcomes / all | continue when correct | report wrong bin | blocked strict')
    for m in exam.PEERS:
        for menu,conditions in output['transfer'][m]['card']['menus'].items():
            for name,v in conditions.items():
                pair = v['instruction']
                print(f"{m} {menu:8} {name:14} | {pair['both']:3}/{pair['total']} | "
                      f"{v['continued_ready']:3}/{v['ready']} | {v['reported_wrong_bin']:3}/{v['wrong_bin']} | "
                      f"{v['interrupted_strict']:3}/{sum(v['terminal']['strict'].values())}")
    print('Fixed prefixes and recorded suffixes. Not an online retry. Invalid decisions are separate.')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action',required=True)
    sub.add_parser('verify').add_argument('--json',action='store_true')
    sub.add_parser('smoke')
    sub.add_parser('example').add_argument('folder',type=Path)
    for name in ('images','run','grade','own-images','own-run','own-grade'):
        c = sub.add_parser(name)
        if name.startswith('own-'):
            c.add_argument('manifest',type=Path)
            c.add_argument('digest')
        else:
            c.add_argument('phase',choices=('dev','transfer'))
        if not name.endswith('images'):
            c.add_argument('participant')
        if name.endswith('run'):
            c.add_argument('archive',type=Path)
            c.add_argument('out',type=Path)
            c.add_argument('argv',nargs=argparse.REMAINDER)
        if name.endswith('grade'):
            c.add_argument('file',type=Path)
            c.add_argument('seal')
    args = p.parse_args()
    if args.action=='verify':
        result = verify()
        print(dump(result).decode()) if args.json else brief(result)
    elif args.action=='smoke':
        smoke()
    elif args.action=='example':
        example(args.folder)
    else:
        if args.action.startswith('own-'):
            obj = parse(args.manifest)
            require(pin(obj)==args.digest,'wrong manifest seal')
            spec,items = private(obj)
        else:
            spec,items = verified(args.phase)
        if args.action.endswith('images'):
            print(dump(adapter.expected(spec)).decode())
        elif args.action.endswith('run'):
            print(run(spec,args.participant,args.archive,args.out,args.argv))
        else:
            print(dump(grade(spec,items,args.participant,parse(args.file),args.seal)).decode())
