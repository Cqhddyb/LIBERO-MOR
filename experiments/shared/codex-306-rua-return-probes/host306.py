"""Trusted image reader and receipt checker. Run the stateless boolean peer in a child."""
import base64
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if (HERE/'worker306.py').is_file():
    import worker306 as peer
else:  # Local audit only; the enrolled worker differs only in its allowed field name.
    sys.path.insert(0, str(HERE.parent/'codex-300-rua-live-split'))
    import worker300 as peer

need, encode, pin, sha = peer.need, peer.encode, peer.pin, peer.sha


def read(path):
    buf = path.read_bytes()
    if path.suffix == '.gz':
        buf = gzip.decompress(buf)
    item = json.loads(buf)
    need(buf == encode(item)+b'\n', 'noncanonical input')
    return item


def lines(path):
    raw = path.read_bytes()
    items = [json.loads(line) for line in raw.splitlines()]
    need(b''.join(encode(o)+b'\n' for o in items)==raw, 'incomplete stream')
    return items


def save(path, doc):
    with path.open('xb') as fp:
        fp.write(encode(doc)+b'\n')


def materialize(root, q):
    import numpy as np
    code = q['capture']
    need(set(q)=={'capture','text','images','key'} and len(code)==64 and bytes.fromhex(code).hex()==code,
         'bad source')
    src = root/code/'private.npz'
    need(src.is_file() and src.resolve()==src, 'missing private record')
    views = []
    with np.load(src, allow_pickle=False) as archive:
        for k in ('agentview_color','robot0_eye_in_hand_color'):
            image = archive[k]
            need(image.dtype==np.uint8 and image.shape==(256,256,3), 'bad RGB')
            views.append(image.tobytes())
    need([sha(x) for x in views]==q['images'], 'different camera input')
    packet = encode(dict(text=q['text'], rgb=base64.b64encode(b''.join(views)).decode('ascii')))
    need(peer.unpack(packet)[0]==q['key'] and q['text'] not in peer.PROBES, 'different question')
    return packet


def audit(doc, plan, anchor, root=None):
    need(set(doc)=={'phase','plan','gate','calls','host'} and doc['phase']==plan['phase'] and
         doc['plan']==pin(plan) and doc['gate']['anchor']==anchor, 'wrong plan or anchor')
    gate = doc['gate']
    need(pin([gate['profile'],[dict(c,local_ns=0) for c in gate['checks']]])==anchor and
         set(gate)=={'anchor','profile','checks'} and len(gate['checks'])==4, 'gate mismatch')
    for c in gate['checks']:
        peer.check(c)
    seen = {}
    for q,c,w in zip(plan['requests'], doc['calls'], doc['host'], strict=True):
        peer.check(c)
        key = q['key']
        need(c['question']==key==sha(bytes.fromhex(sha(q['text'].encode())+''.join(q['images'])))
             and c['prompt']==sha(q['text'].encode()) and key not in seen and
             (root is None or c['packet']==sha(materialize(root,q))), 'misrouted call')
        reply = dict(question=key,answer=c['answer'])
        need(w==dict(question=key,packet=c['packet'],reply=pin(reply),wait_ns=w['wait_ns']) and
             type(w['wait_ns']) is int and w['wait_ns']>=c['local_ns'], 'different answer or impossible clock')
        seen[key] = c['answer']
    return seen


def collect(folder, plan, anchor, root):
    child = folder/'peer'
    doc = dict(phase=plan['phase'], plan=pin(plan), gate=read(child/'gate.json'),
               calls=lines(child/'calls.jsonl'), host=lines(folder/'host.jsonl'))
    need(read(folder/'order.json')==dict(plan=pin(plan),anchor=anchor) and
         lines(folder/'issued.jsonl')==[dict(question=r['question'],packet=r['packet']) for r in doc['calls']],
         'incomplete or repeated issue')
    audit(doc,plan,anchor,root)
    return doc


def run(model, phase, digest, anchor, root):
    need(phase in ('dev','transfer') and peer.__name__=='worker306', 'unregistered peer')
    plan = read(Path(phase+'.plan.gz'))
    qs = plan['requests']
    need(pin(plan)==digest and plan['phase']==phase and plan['anchor']==anchor and
         len({q['key'] for q in qs})==len(qs)=={'dev':112,'transfer':4088}[phase], 'not the issued panel')
    folder = Path(phase)
    folder.mkdir()
    save(folder/'order.json',dict(plan=digest,anchor=anchor))
    for q in qs:
        materialize(root,q)
    cmd = [sys.executable,'-I','-B','-u',str(HERE/'worker306.py'),str(model),'peer',anchor]
    with (folder/'issued.jsonl').open('xb') as sent, (folder/'host.jsonl').open('xb') as log, \
            subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            hello = encode(dict(gate=anchor))+b'\n'
            proc.stdin.write(hello)
            proc.stdin.flush()
            need(proc.stdout.readline(1024)==hello,'gate failed')
            for i,q in enumerate(qs,1):
                payload = materialize(root,q)
                note = dict(question=q['key'],packet=sha(payload))
                sent.write(encode(note)+b'\n')
                sent.flush()
                start = perf_counter_ns()
                proc.stdin.write(payload+b'\n')
                proc.stdin.flush()
                line = proc.stdout.readline(1024)
                cost = perf_counter_ns()-start
                r = json.loads(line)
                need(line==encode(dict(question=q['key'],answer=r['answer']))+b'\n' and
                     r['answer'] in ('true','false','INVALID'), 'invalid response')
                log.write(encode(dict(note,reply=pin(r),wait_ns=cost))+b'\n')
                log.flush()
                if i%100==0:
                    print('RETURNED',i,flush=True)
            proc.stdin.close()
            need(not proc.stdout.read() and proc.wait()==0,'unsealed worker')
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
            raise
    receipt = collect(folder,plan,anchor,root)
    save(folder/'sealed.json',receipt)
    print('SEALED',phase,len(qs),pin(receipt),flush=True)


if __name__=='__main__':
    model, phase, digest, anchor, root = sys.argv[1:]
    run(Path(model),phase,digest,anchor,Path(root))
