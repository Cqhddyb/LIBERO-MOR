"""One paired probe on existing hand-backs. No destination, final report or counterfactual model calls."""
import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-275-rua-clarify-destination')]
import infer276 as worker
import card275 as parent
from card275 import e, policy, tree, pin, encode, need
from exam275 import old, host, sha

MODES = ('clear','supplied')
ARMS = ('current',*worker.HEADERS)
SOURCE = '11afda03fbb3fdd98b412829f656544d458f51f944087e435eaad62936e34c3c'


@lru_cache(None)
def sources():
    need(pin(parent.checked())==SOURCE,'275 ledger changed')
    data = e.skill.read(e.HERE/'answers.json')
    picked = parent.bench.read_submission(data)
    seen = set().union(*(d.keys() for d in picked.values()))
    previous = {r['row']['key']:r for r in tree.parents()[1]}
    need(len(previous)==40,'incomplete historical archive')
    for r in previous.values():
        for q,d in zip(r['queries'],r['row']['online']['decisions'],strict=True):
            seen.add(sha(bytes.fromhex(q['prompt']+''.join(d['rgb']))))
    return picked,seen,previous


def edit(text,arm):
    need(arm in worker.HEADERS and text.startswith(policy.TAG) and text.count(policy.TAG)==1,
         'not a single registered header')
    new = worker.HEADERS[arm]+'\n'+text[len(policy.TAG):]
    need(new.split('\n',1)[1]==text.split('\n',1)[1],'changed body')
    return new


@lru_cache(None)
def trials(split):
    bank = old.bank()
    choices,seen,previous = sources()
    dialogue = e.transcript(split,choices[split])
    requests = []
    for j,c in enumerate(policy.cases(split)):
        clear,_,supplied = dialogue[j*3:j*3+3]
        original = previous[c.key]
        hist = clear['history'][:2]
        need(hist==supplied['history'][:2]==[q['reply']['choice'] for q in original['queries'][:2]] and
             clear['first'] in ('PLATE','BASKET'),'different upstream actions')
        legacy_key,body,pixels = bank.question(c,hist)
        q = original['queries'][2]
        initial = original['row']['online']['decisions'][2]
        node = bank.nodes[tree.node(c,hist)]
        need(q['prompt']==sha(body.encode()) and legacy_key in seen and pixels==initial['rgb']==node['rgb'] and
             node['opening']==initial['opening'],'different historical hand-back')
        prefix = original['row']['physical']['prefixes']['240']
        for action in ('RETRACT','RETRY'):
            leaf = bank.ends[tree.node(c,[*hist,action])]
            need(leaf['physical']['common']['prefixes']['240']==prefix,'different physical hand-back')
        for row,mode in zip((clear,supplied),MODES,strict=True):
            stage,k,t,rgb = policy.message(bank,c,hist,mode=='clear',mode=='supplied')
            need(row['case']==c.key and row['mode']==mode and k==row['refs'][1] and
                 rgb==pixels and stage==2 and row['history'][2]==choices[split][k] and
                 (mode!='clear' or t==policy.TAG+body),'unmatched 275 input')
            requests.append(dict(case=c,mode=mode,hist=hist,base=k,text=t,rgb=rgb,prefix=prefix,
                                 current=choices[split][k],historical=q['reply']['choice'] if mode=='clear' else None))
    return requests


def probes(split):
    for r in trials(split):
        for arm in worker.HEADERS:
            text = edit(r['text'],arm)
            key = tree.question_id(text,r['rgb'])
            need(key not in sources()[1],'attempt to repeat a prior question')
            yield r,arm,key,text


def walk(split,ask):
    answered = {}
    for r,arm,key,text in probes(split):
        if key not in answered:
            word = ask(2,key,text,r['rgb'])
            need(word in ('RETRY','RETRACT','INVALID'),'wrong action')
            answered[key] = word
    return answered


def transcript(split,answers):
    need(answers==walk(split,lambda stage,k,*args:answers[k]),'extra answers')
    return [dict(case=r['case'].key,mode=r['mode'],arm=arm,refs=[k],history=[answers[k]])
            for r,arm,k,_ in probes(split)]


def plan(images=None):
    checks = {}
    issued = set()
    for split,expected in (('dev',32),('transfer',128)):
        stamps = []
        for r,arm,k,text in probes(split):
            need(k not in issued,'duplicate within or across splits')
            issued.add(k)
            if images is not None:
                pair = images[tree.pixel_id(r['rgb'])]
                new = tree.payload(text,pair)[:-1]
                need(worker.unpack(new)[:3]==(2,k,text),'unaccepted intervention')
                old_packet = tree.payload(r['text'],pair)[:-1]
                need(worker.parent.unpack(old_packet)[:3]==(2,r['base'],r['text']),'unmatched reference')
            stamps.append([r['case'].key,r['mode'],arm,r['base'],r['prefix'],k])
        need(len(stamps)==expected,'question count changed')
        checks[split] = dict(questions=len(stamps),digest=pin(stamps))
    return dict(schema='rua-handback-header-v1',roster=old.ROSTER,source=SOURCE,worker=worker.profile(),
                reader=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),checks=checks)


def locked():
    doc = plan()
    need(pin(doc)==pin(e.skill.read(HERE/'plan.json')),'header contract changed')
    return pin(doc)


def verify(doc,prior=(),images=None):
    return host.bind(doc['split'],doc,worker.profile(),walk,locked(),images,prior,worker.GATE)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    p = plan(tree.read_images(old.bank(),args.archive) if args.archive else None)
    if args.write:
        tree.save(HERE/'plan.json',p)
    print(locked(),pin(worker.profile()),p['checks'])
