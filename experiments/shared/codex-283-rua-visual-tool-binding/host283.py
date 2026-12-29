"""Trusted host: check stored frames, query an isolated worker once, seal two logs."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import infer283 as worker
from infer283 import dump,pin,sha,require,SIZE

PROFILE = '6bb35f66a73a31bdf170c1220cd3bd77d04a66bdf3350a71f587255da088f31d'
GRAY = bytes([127])*SIZE


def read(path):
    require(path.is_file() and not path.is_symlink(),'invalid file')
    buf = path.read_bytes()
    if path.suffix=='.gz':
        buf = gzip.decompress(buf)
    data = json.loads(buf)
    require(buf==dump(data)+b'\n','unexpected formatting')
    return data


def save(path,data):
    with path.open('xb') as out:
        out.write(dump(data)+b'\n')


def valid(k):
    return type(k) is str and len(k)==64 and all(c in '0123456789abcdef' for c in k) and int(k,16)>0


def call(row,key,text,packet=None):
    require(set(row)=={'question','prompt','packet','token_digest','input_tokens','logits','letter','local_ns'}
            and row['question']==key and row['prompt']==sha(text.encode()) and valid(row['packet']) and
            (packet is None or row['packet']==sha(packet)) and valid(row['token_digest']) and
            row['letter']==worker.choose(row['logits']) and
            all(type(row[k]) is int and row[k]>0 for k in ('input_tokens','local_ns')),'invalid inference receipt')


def gate(doc,anchor=None):
    require(set(doc)=={'checks','profile','anchor'} and pin(doc['profile'])==PROFILE==pin(worker.profile()) and
            len(doc['checks'])==2,'profile or synthetic check count')
    packet = worker.wire(worker.QUESTION,bytes(SIZE*2))
    key,text,_ = worker.unpack(packet)
    for r in doc['checks']:
        call(r,key,text,packet)
        require(r['letter']=='A' and pin(dict(r,local_ns=0))==doc['anchor'],'unstable gate')
    require(anchor is None or anchor==doc['anchor'],'new synthetic anchor')
    return doc['anchor']


def materialize(item,roots):
    require(set(item)=={'text','images','source','key'} and valid(item['key']),'unexpected host input')
    if item['source'] is None:
        rgb = [GRAY,GRAY]
    else:
        import numpy as np
        layout,key = item['source']
        require(type(layout) is int and layout in (0,1) and valid(key),'unknown camera receipt')
        src = roots[layout]/key/'private.npz'
        require(src.is_file() and src.resolve()==src,'missing private array')
        rgb = []
        with np.load(src,allow_pickle=False) as z:
            for name in ('agentview_color','robot0_eye_in_hand_color'):
                img = z[name]
                require(img.shape==(256,256,3) and img.dtype==np.uint8,'invalid view')
                rgb.append(img.tobytes())
    require([sha(x) for x in rgb]==item['images'],'unmatched handover')
    packet = worker.wire(item['text'],b''.join(rgb))
    require(worker.unpack(packet)[0]==item['key'] and item['text']!=worker.QUESTION,'different packet')
    return packet


def lines(path):
    buf = path.read_bytes()
    docs = [json.loads(row) for row in buf.splitlines()]
    require(b''.join(dump(v)+b'\n' for v in docs)==buf,'incomplete audit trail')
    return docs


def verify(doc,plan,anchor,roots=None):
    require(set(doc)=={'gate','phase','protocol','plan','calls','host'} and doc['phase']==plan['phase']
            and doc['protocol']==plan['protocol'] and doc['plan']==pin(plan),'broken phase binding')
    gate(doc['gate'],anchor)
    answers = {}
    for item,c,r in zip(plan['requests'],doc['calls'],doc['host'],strict=True):
        key = item['key']
        require(key not in answers,'duplicate response')
        call(c,key,item['text'],None if roots is None else materialize(item,roots))
        require(r==dict(question=key,packet=c['packet'],answer=pin(c),wait_ns=r['wait_ns']) and
                type(r['wait_ns']) is int and r['wait_ns']>=c['local_ns'],'host/worker mismatch')
        answers[key] = c['letter']
    return answers


def collect(folder,plan,anchor,roots):
    child = folder/'worker'
    doc = dict(phase=plan['phase'],protocol=plan['protocol'],plan=pin(plan),gate=read(child/'gate.json'),
               calls=lines(child/'calls.jsonl'),host=lines(folder/'host.jsonl'))
    issued = lines(folder/'issued.jsonl')
    require(issued==[dict(question=r['question'],packet=r['packet']) for r in doc['calls']],
            'unresolved request')
    verify(doc,plan,anchor,roots)
    return doc


def execute(model,folder,plan,anchor,roots):
    require(folder==Path(plan['phase']) and folder.name in ('dev','transfer') and plan['requests'] and
            valid(anchor) and 'RUA_GATE_ANCHOR' not in os.environ,'no authorization')
    folder.mkdir()
    save(folder/'order.json',dict(plan=pin(plan),anchor=anchor))
    require(len(set(x['key'] for x in plan['requests']))==len(plan['requests']),'duplicate input')
    for item in plan['requests']:
        materialize(item,roots)
    cmd = [sys.executable,'-B','-I','-u',str(HERE/'infer283.py'),str(model),'worker']
    env = dict(os.environ,RUA_GATE_ANCHOR=anchor)
    with (folder/'issued.jsonl').open('xb') as issued, (folder/'host.jsonl').open('xb') as log, \
            subprocess.Popen(cmd,cwd=folder,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        approved = json.loads(child.stdout.readline(5000))
        gate(approved,anchor)
        for k,item in enumerate(plan['requests']):
            packet = materialize(item,roots)
            note = dict(question=item['key'],packet=sha(packet))
            issued.write(dump(note)+b'\n')
            issued.flush()
            t = time.perf_counter_ns()
            child.stdin.write(packet+b'\n')
            child.stdin.flush()
            result = child.stdout.readline(4096)
            elapsed = time.perf_counter_ns()-t
            c = json.loads(result)
            require(result==dump(c)+b'\n','incomplete response')
            call(c,item['key'],item['text'],packet)
            require(elapsed>=c['local_ns'],'timing mismatch')
            log.write(dump(dict(note,answer=pin(c),wait_ns=elapsed))+b'\n')
            log.flush()
            if (k+1)%100==0:
                print('RETURNED',k+1,flush=True)
        child.stdin.close()
        require(child.stdout.read()==b'' and child.wait()==0,'unexpected peer exit')
    doc = collect(folder,plan,anchor,roots)
    require(doc['gate']==approved,'changed anchor')
    save(folder/'sealed.json',doc)
    print('SEALED',folder.name,len(doc['calls']),pin(doc),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',type=Path)
    p.add_argument('phase',choices=('dev','transfer'))
    p.add_argument('permit')
    p.add_argument('anchor')
    p.add_argument('roots',type=Path,nargs=2)
    a = p.parse_args()
    spec = read(Path(a.phase+'.plan.gz'))
    require(pin(spec)==a.permit and spec['phase']==a.phase and pin(worker.profile())==PROFILE,'wrong dispatch')
    execute(a.model,Path(a.phase),spec,a.anchor,a.roots)
