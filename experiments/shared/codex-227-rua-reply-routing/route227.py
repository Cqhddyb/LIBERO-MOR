"""Paired callback-order stress test on existing reports. No action, clock, model or new episode."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-225-rua-judge-target'))
import ledger225 as original
from ledger225 import digest, require, write, card131, card176
from vla_diag_rua_replies import ReplyBatch, Question, Delivery
import release_forks

STAGES = dict(pick=0,place=140,release=240,report=280)
ORDERS = ((0,1),(1,0))
ROSTER = 'c04b4e70dae555d06d761986f9ff4417a617a30f7bbaa1ebd46b5086c93f9156'
PILOT = 'bfbef3494330a76efa3b8a750f1b275e7532e3bc6ab6b237dde8fb8c77257b1f'


def schedule():
    """Bind input identities and pairs, not the answer values or scores."""
    parent = original.frozen()
    require(digest(parent)==original.ROSTER,'source registration changed')
    panels = {}
    for name,src in original.SOURCES.items():
        raw = gzip.decompress((src.HERE/'episodes.json.gz').read_bytes())
        require(hashlib.sha256(raw).hexdigest()==parent['sources'][name],'source ledger changed')
        items = json.loads(raw)['records']
        choices = card131.wire.OPTIONS if name=='living' else card176.model.OPTIONS
        splits = {}
        for split,group in parent['panels'][name].items():
            docs = [item for item in items if (item['row']['init']==0)==(split=='development')]
            rows = []
            for t,item in zip(group['plan']['trials'],docs,strict=True):
                r = item['row']
                require(t['id']==r['key'] and t['interrupted'] is r['fault'] and t['final']==r['goal'] and
                        t['surface']==item.get('room','living') and (t['initial']!=t['final']) is r['switch'],
                        'source order or goal mismatch')
                questions = []
                for (stage,tick),call,obs,menu in zip(STAGES.items(),item['queries'],r['online']['decisions'],
                                                       choices,strict=True):
                    require(obs['reused'] is False,'expected a fresh call')
                    questions.append(digest([item['trace']['manifest_sha256'],stage,tick,call['prompt'],
                                             call['reply']['query'],obs['rgb'],obs['opening'],menu]))
                rows.append(dict(**t,layout=r['init'],packets=questions))
            for a,b in zip(rows[::2],rows[1::2],strict=True):
                require(not a['interrupted'] and b['interrupted'] and a['id']!=b['id'] and
                        all(a[k]==b[k] for k in ('surface','layout','initial','final')),'mismatched requests')
            splits[split] = dict(requests=group['pin'],trials=rows)
        panels[name] = dict(menu=[list(opts) for opts in choices],splits=splits)
    return dict(schema='hybrid-reply-routing-v1',parent=original.ROSTER,sources=original.LEDGERS,stages=STAGES,
                orders=[list(order) for order in ORDERS],panels=panels)


def frozen():
    data = json.loads((HERE/'plan.json').read_bytes())
    require(digest(data)==ROSTER==digest(schedule()),'changed routing registration')
    return data


def route(qs,choices,order):
    """The callback retains the submission index. Never take a slot number from an answer."""
    require(order in ORDERS and len(qs)==len(choices)==2,'expected one matched pair')
    host = ReplyBatch(qs,replay=True)
    tickets = host.tickets
    for i in order:
        host.receive(tickets[i],sent=qs[i],answer=choices[i])
    delivered = [host.take(ticket,current=q) for q,ticket in zip(qs,tickets,strict=True)]
    for d,q,word in zip(delivered,qs,choices,strict=True):
        require(word in q.menu or word=='INVALID','unexpected source decision')
        expected = Delivery(q,'invalid',None) if word=='INVALID' else Delivery(q,'accepted',word)
        require(d==expected,'misdelivered answer')
    return [asdict(result) for result in delivered]


def declarations(truth,answers):
    require(len(answers)==len(truth) and all(type(x) is bool for x in truth),'unjudged declaration')
    return dict(n=len(answers),strict=sum(truth),done=answers.count('DONE'),
                false_done=sum(not ok and a=='DONE' for ok,a in zip(truth,answers,strict=True)),
                missed=sum(ok and a=='FAILED' for ok,a in zip(truth,answers,strict=True)),
                invalid=answers.count('INVALID'))


def panel(plan,name,split,ref):
    meta = plan['panels'][name]
    jobs = meta['splits'][split]['trials']
    docs = [x for x in original.parent(name) if (x['row']['init']==0)==(split=='development')]
    require([x['row']['key'] for x in docs]==[j['id'] for j in jobs],'wrong trial order')
    totals = {stage:dict(pairs=0,identical_packets=0,changed_pairs=0,in_order_verified=0,
                         reversed_verified=0,wrong_slot_if_positional=0) for stage in STAGES}
    release = dict(eligible=0,appropriate=0,reversed_appropriate=0)
    truth,claims,wrong,receipts = [],[],[],[]
    for i in range(0,len(jobs),2):
        pair = docs[i:i+2]
        a,b = pair
        if name=='living':
            eligible = release_forks.reason(a['row'],b['row'])=='eligible'
        else:
            eligible = card176.reason(a,b)=='eligible'
        for k,(stage,tick) in enumerate(STAGES.items()):
            qs = [Question(str(j),task['id'],tick,stage,task['packets'][k],tuple(meta['menu'][k]),None)
                  for j,task in enumerate(jobs[i:i+2])]
            words = [r['queries'][k]['reply']['choice'] for r in pair]
            direct,reverse = [route(qs,words,order) for order in ORDERS]
            require(direct==reverse,'arrival order changed the result')
            receipts.append([digest(direct),digest(reverse)])
            v = totals[stage]
            v['pairs']+=1
            v['identical_packets']+=qs[0].packet==qs[1].packet
            v['changed_pairs']+=words[0]!=words[1]
            v['in_order_verified']+=len(direct)
            v['reversed_verified']+=len(reverse)
            v['wrong_slot_if_positional']+=sum(qs[j].episode!=qs[slot].episode for slot,j in enumerate(ORDERS[1]))
            # Independent local negative controls. Never use an altered release to construct a terminal outcome.
            if stage=='release' and eligible:
                release['eligible']+=1
                release['appropriate']+=words==['RETRACT','RETRY']
                release['reversed_appropriate']+=words[::-1]==['RETRACT','RETRY']
            if stage=='report':
                truth.extend(r['row']['physical']['process']['terminal']['strict'] for r in pair)
                claims.extend(words)
                wrong.extend(words[::-1])
    expected = (card131.panel(docs)['agent']['correctly_routed_release_pairs'] if name=='living'
                else card176.recovery(docs))
    require(release['eligible']==expected['eligible']['n'] and
            release['appropriate']==expected['appropriate_both']['n'],'different original release opportunity')
    correct,swapped = declarations(truth,claims),declarations(truth,wrong)
    require(correct['strict']==ref['strict'] and correct['done']==swapped['done']==ref['done'] and
            correct['false_done']==ref['false_done']['n'] and correct['missed']==ref['missed']['n'],
            'declaration or physical label drift')
    return dict(episodes=len(docs),recorded_calls=4*len(docs),pairs=len(docs)//2,checks=totals,
                release=release,report=dict(bound=correct,positional_reversed=swapped),
                callback_evidence=digest(receipts))


def check(split,*,save_result=False):
    require(split in ('development','transfer'),'unexpected split')
    if split=='transfer':
        require(PILOT and digest(check('development'))==PILOT,'unconfirmed pilot')
    plan = frozen()
    ref = original.check(split)
    result = dict(roster=ROSTER,split=split,source_audit=digest(ref),new_model_calls=0,new_episodes=0,
                  panels={name:panel(plan,name,split,ref[name]['all']) for name in plan['panels']})
    path = HERE/(split+'.json')
    if save_result:
        write(path,result)
    require(path.read_bytes().replace(b'\r\n',b'\n')==card131.encode(result)+b'\n','result drift')
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=('roster','development','transfer'))
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    if args.mode=='roster':
        if args.write:
            write(HERE/'plan.json',schedule())
        print(digest(schedule()) if args.write else digest(frozen()))
    else:
        doc = check(args.mode,save_result=args.write)
        print(digest(doc))
        print(json.dumps(doc,sort_keys=True,indent=2))
