"""Meter a new stateless peer against the immutable Tree-40 host, without passing labels."""
import json
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-137-rua-tree-real-worker')]
import exam137 as old
from exam137 import tree, wire, skill, sha, encode, need
from infer274 import pin, synthetic
import infer274 as peer


def check_call(row,stage,key,text,packet,spec):
    need(set(row)=={'stage','question','answer','prompt','packet','input_tokens','tokens','local_ns','response'}
         and type(row['stage']) is int and row['stage']==stage and row['question']==key and
         row['prompt']==sha(text.encode()) and row['packet']==packet and
         row['answer'] in (*spec['menu'][stage],'INVALID') and
         all(type(row[k]) is str and re.fullmatch('[a-f0-9]{64}',row[k]) for k in ('response','packet')) and
         all(type(row[n]) is int and row[n]>0 for n in ('input_tokens','tokens','local_ns')) and
         row['tokens']<=spec['limits'][stage],'wrong call or invalid meter')


def gate(doc,spec,expected=None):
    need(set(doc)=={'profile','checks'} and pin(doc['profile'])==pin(spec) and len(doc['checks'])==2,
         'different decoding contract')
    k,q,text,_ = peer.unpack(synthetic())
    for row in doc['checks']:
        check_call(row,k,q,text,sha(synthetic()),spec)
    stamps = {pin({k:v for k,v in row.items() if k!='local_ns'}) for row in doc['checks']}
    need(len(stamps)==1 and (expected is None or stamps=={expected}) and
         ('synthetic' not in spec or stamps=={spec['synthetic']}),'different synthetic gate')
    return next(iter(stamps))


def bind(split,log,spec,walk,protocol,images=None,prior=(),anchor=None):
    need(split in ('dev','transfer') and (split=='dev' or prior),'need development first')
    need(set(log)=={'protocol','split','roster','gate','calls','receipts'} and log['roster']==old.ROSTER and
         log['protocol']==protocol and log['split']==split,'wrong source or split')
    gate(log['gate'],spec,anchor)
    calls,receipts = log['calls'],log['receipts']
    need(len(calls)==len(receipts)>0,'missing answer')
    answered = {}
    def lookup(stage,key,text,rgb):
        i = len(answered)
        need(key not in prior and key not in answered and i<len(calls) and key==tree.question_id(text,rgb),
             'duplicate, misbound or missing request')
        c,r = calls[i],receipts[i]
        check_call(c,stage,key,text,r['packet'],spec)
        if images is not None:
            need(c['packet']==sha(tree.payload(text,images[tree.pixel_id(rgb)])[:-1]),'different image or wire')
        need(type(r['wait_ns']) is int and r['wait_ns']>=c['local_ns'] and
             r==dict(question=key,answer=c['answer'],packet=c['packet'],wait_ns=r['wait_ns']),
             'different host/worker receipts')
        answered[key] = c['answer']
        return c['answer']
    need(walk(split,lookup)==answered and len(calls)==len(answered),'unreachable calls')
    return answered


def run(folder,archive,split,argv,walk,unpack,prior=(),precheck=None):
    """Trusted host. The worker gets only a single text plus two images per turn."""
    need(split in ('dev','transfer') and (split=='dev' or prior),'missing development ledger')
    images = tree.read_images(old.bank(),archive)
    folder.mkdir()
    receipts = []
    issued = set(prior)
    def request(stage,key,text,rgb):
        need(key not in issued,'attempt to repeat a question')
        line = tree.payload(text,images[tree.pixel_id(rgb)])
        need(unpack(line[:-1])[:3]==(stage,key,text),'changed prompt or worker vocabulary')
        if precheck:
            precheck()
        issued.add(key)
        lock = folder/'pending.json'
        tree.save(lock,dict(question=key))
        start = time.perf_counter_ns()
        reply = exchange(line)
        elapsed = time.perf_counter_ns()-start
        word = tree.parse_reply(reply,key)
        row = dict(question=key,answer=word,packet=sha(line[:-1]),wait_ns=elapsed)
        need(reply==encode(dict(question=key,answer=word))+b'\n','noncanonical response')
        tree.save(folder/f'{len(receipts):03d}.json',row)
        receipts.append(row)
        lock.unlink()
        if len(receipts)%10==0:
            print('received',len(receipts),'distinct questions',flush=True)
        return word
    with tree.worker(argv,600) as exchange:
        walk(split,request)
    tree.save(folder/'finished',pin(receipts))


def seal(folder,archive,split,spec,walk,protocol,prior,anchor):
    need(not (folder/'pending.json').exists(),'unresolved input')
    raw = (folder/'calls.jsonl').read_bytes()
    calls = [json.loads(line) for line in raw.splitlines()]
    need(raw==b''.join(encode(c)+b'\n' for c in calls),'changed sidecar')
    receipts = [skill.read(folder/f'{i:03d}.json') for i in range(len(calls))]
    need(len(list(folder.glob('[0-9]*.json')))==len(calls) and skill.read(folder/'finished')==pin(receipts),
         'incomplete or interrupted exchange')
    result = dict(protocol=protocol,split=split,roster=old.ROSTER,gate=skill.read(folder/'gate.json'),
                  calls=calls,receipts=receipts)
    bind(split,result,spec,walk,protocol,tree.read_images(old.bank(),archive),prior,anchor)
    return result


def contract():
    spec = peer.profile()
    need(tuple(map(tuple,spec['menu']))==wire.OPTIONS and tuple(spec['limits'])==old.model.LIMITS,
         'changed legacy interface')
    return pin(dict(tree=old.bank().pin,worker=spec,reader=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
                    walk=sha(Path(old.__file__).read_bytes().replace(b'\r\n',b'\n'))))


if __name__=='__main__':
    print('host',contract(),'worker',pin(peer.profile()))
    if len(sys.argv)==2:
        print('verified image pairs',len(tree.read_images(old.bank(),Path(sys.argv[1]))))
