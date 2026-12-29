"""Build a second immutable peer from 283 by replacing only the checkpoint and its two pins."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-283-rua-visual-tool-binding'))
import exam283 as prior
from exam283 import pin,sha,require,read,dump,api
from tools283 import independent
import vla_diag_rua_paired_tools as paired

CHECKPOINT = '611e97f3f5c029ccc5f7d99bc6a74f27abfaf90c8875956e186d53defbd0d44e'
LOCK = HERE.parent/'codex-030-benchmark-execution'/'router8_pin.json'
BASE = {'dev':'4c2fffa51cd226b555a0e650ab80769a8d3a1a5a37eb7e5c55e44cdb84aef17a',
        'transfer':'0af1ccb9c103ff97af9614f1ade72699c0dea86917336c2345db3c9c614d4da6'}


def replace_one(path,old,new):
    b = path.read_bytes().replace(b'\r\n',b'\n')
    require(b.count(old.encode())==1 and old!=new,'ambiguous checkpoint substitution')
    return b.replace(old.encode(),new.encode())


def build():
    require(pin(prior.protocol())=='6aee42087ea86ae689cde8ad81628ecc5ede7aabba381a6fcdc7755f4203ed2e' and
            pin(prior.worker.profile())==prior.host.PROFILE,'original peer changed')
    weights = json.loads(LOCK.read_bytes())
    require(pin(weights)==CHECKPOINT,'unregistered weights')
    worker = replace_one(prior.HERE/'infer283.py',prior.worker.SNAPSHOT,CHECKPOINT)
    profile = dict(prior.worker.profile(),snapshot=CHECKPOINT,checkpoint=weights['revision'],worker=sha(worker))
    host = replace_one(prior.HERE/'host283.py',prior.host.PROFILE,pin(profile))
    return {'host283.py':host,'infer283.py':worker,'snapshot.json':dump(weights)+b'\n'},profile


SOURCES,PROFILE = build()
PEER = pin(PROFILE)


def protocol():
    return dict(schema='paired-visual-routers-v1',sources={k:sha(b) for k,b in SOURCES.items()},peer=PEER,
                baseline=BASE,scripts={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n'))
                                       for p in (Path(__file__),Path(paired.__file__))})


def panels():
    result = {}
    for phase,(old,refs) in prior.panels().items():
        require(pin(old)==BASE[phase],'changed question schedule')
        result[phase] = (dict(old,protocol=pin(protocol())),refs)
    return result


def gate(doc,anchor=None):
    require(set(doc)=={'checks','profile','anchor'} and pin(doc['profile'])==PEER and len(doc['checks'])==2,
            'unregistered 8B peer')
    w = prior.worker
    packet = w.wire(w.QUESTION,bytes(w.SIZE*2))
    key,text,_ = w.unpack(packet)
    for check in doc['checks']:
        prior.host.call(check,key,text,packet)
        require(check['letter']=='A' and pin(dict(check,local_ns=0))==doc['anchor'],'unstable anchor')
    require(anchor is None or anchor==doc['anchor'],'different communication anchor')
    return doc['anchor']


def align(a,b):
    for k in ('question','prompt','packet','token_digest','input_tokens'):
        require(a[k]==b[k],'different input: '+k)


def verify(doc,plan,anchor):
    phase = plan['phase']
    parent = read(prior.HERE/(phase+'.json.gz'))
    require(pin(parent)==read(prior.HERE/'card.json')[phase]['receipts'] and parent['plan']==BASE[phase],
            'changed parent log')
    require(set(doc)=={'gate','phase','protocol','plan','calls','host'} and doc['phase']==phase and
            doc['protocol']==plan['protocol']==pin(protocol()) and doc['plan']==pin(plan) and
            pin(dict(plan,protocol=parent['protocol']))==BASE[phase],'different schedule')
    gate(doc['gate'],anchor)
    align(parent['gate']['checks'][0],doc['gate']['checks'][0])
    answers = {}
    for item,c,r,baseline in zip(plan['requests'],doc['calls'],doc['host'],parent['calls'],strict=True):
        key = item['key']
        require(key not in answers,'duplicate response')
        prior.host.call(c,key,item['text'])
        align(baseline,c)
        require(r==dict(question=key,packet=c['packet'],answer=pin(c),wait_ns=r['wait_ns']) and
                type(r['wait_ns']) is int and r['wait_ns']>=c['local_ns'],'broken host evidence')
        answers[key] = c['letter']
    return answers


def evaluate():
    old_card = prior.evaluate()
    require(pin(old_card)==pin(read(prior.HERE/'card.json')),'changed 2B result')
    anchor = gate(read(HERE/'gate.json'))
    result = dict(protocol=pin(protocol()),anchor=anchor,first='2B',second='8B')
    for phase,(plan,refs) in panels().items():
        old = read(prior.HERE/(phase+'.json.gz'))
        first = {c['question']:c['letter'] for c in old['calls']}
        doc = read(HERE/(phase+'.json.gz'))
        second = verify(doc,plan,anchor)
        table = api.card(refs,second)
        independent(refs,plan,doc,table)
        independent(refs,plan,old,old_card[phase]['card'])
        delta = paired.contrast(refs,first,second)
        for view in ('real','gray'):
            for menu in api.ALIASES:
                for k,row in delta[view][menu].items():
                    for card,which in [(old_card[phase]['card'],'first_only'),(table,'second_only')]:
                        m = card['menus'][menu][view]
                        expected = m['all_eight'] if k=='eight' else m['by_goal'][k]['both']
                        require(row['both']+row[which]==expected,'paired count changed')
        result[phase] = dict(prior=pin(old),receipts=pin(doc),plan=pin(plan),meter=prior.meters(doc),card=table,
                             contrast=delta)
    return result


if __name__=='__main__':
    require(len(sys.argv)==1,'verification only')
    result = evaluate()
    require(pin(result)==pin(read(HERE/'card.json')),'different comparison')
    print(dump(result).decode())
