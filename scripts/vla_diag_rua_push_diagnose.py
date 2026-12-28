"""Evaluate a trusted stateless worker on the matched push hand-back report and decision panel.

This is an offline decision test. The worker receives only JSONL {text, rgb}.
If 219 was already completed with the same worker, reuse all its decisions.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'experiments/shared/codex-220-rua-identify-or-act'))
import card220 as card
from card220 import bank, encode, need, pin, read, save, sha, wire


@lru_cache(None)
def schedule():
    record,questions = card.frozen()
    keys = sorted(questions,key=lambda key:pin([card.VERSION,key]))
    return keys,questions,record['packets']


def commitment():
    keys,_,packets = schedule()
    return pin([card.VERSION,bank.commitment(),[(k,packets[k]) for k in keys]])


def normalize(row,key):
    _,questions,packets = schedule()
    need(type(row) is dict and set(row)=={'question','packet','answer'} and row['question']==key
         and row['packet']==packets[key] and type(row['answer']) is str and len(row['answer'])<=64,'wrong receipt')
    menu = card.worker.NAMES if questions[key]['kind']==-1 else card.worker.ACTS
    answer = row['answer'].strip().upper()
    return answer if answer in menu else 'INVALID'


def reused(bundle):
    need(type(bundle) is dict and set(bundle)=={'plan','rows'} and bundle['plan']==bank.commitment(),
         'not a matching action panel')
    bank.score(bundle['rows'])
    return {r['question']:r for r in bundle['rows']}


def roster(bundle):
    rows = reused(bundle) if bundle is not None else {}
    keys,questions,_ = schedule()
    if rows:
        need(set(rows)=={k for k in keys if questions[k]['kind']>=0},'wrong imported coverage')
    fresh = [k for k in keys if k not in rows]
    return dict(plan=commitment(),prior=pin(bundle) if rows else None,issue=fresh),rows


def score(out):
    """An incomplete directory is evidence of an unfinished run, never a partial score."""
    doc = read(out/'answers.json')
    need(type(doc) is dict and set(doc)=={'plan','prior','rows'} and type(doc['rows']) is list,'bad run')
    request,rows = roster(doc['prior'])
    need(doc['plan']==request['plan'] and read(out/'reservation.json')==request,'different run')
    issued = request['issue']
    need(len(issued)==len(doc['rows']) and {f.stem for f in out.glob('*.sent')}==set(issued),'incomplete run')
    need({f.stem for f in out.glob('*.json')}==set(issued)|{'answers','reservation'},'unexpected receipt')
    for key,r in zip(issued,doc['rows'],strict=True):
        need(read(out/(key+'.sent'))==dict(question=key,packet=schedule()[2][key])
             and read(out/(key+'.json'))==r,'missing reservation or swapped receipt')
        rows[key] = r
    values = {k:normalize(r,k) for k,r in rows.items()}
    return dict(plan=doc['plan'],new_requests=len(issued),reused=192-len(issued),prior=request['prior'],
                live_execution=False,card=card.summarize(values))


def packet(root,k):
    _,qs,packets = schedule()
    q = qs[k]
    raw = (root/str(q['pair'])/'images.rgb').read_bytes()
    need(list(map(sha,bank.pair(raw)))==q['views'],'changed images')
    line = wire.payload(q['text'],raw)
    need(sha(line[:-1])==packets[k],'changed payload')
    return line


def run(root,out,argv,timeout,prior=None,confirm=False):
    need((prior is not None)==confirm,'confirm the same stateless supervisor only when importing 219')
    need(argv and 0<timeout<=3600 and not out.exists(),'expected a command, a valid timeout and a fresh output')
    if prior is not None:
        bank.read_output(prior)
    bundle = None if prior is None else read(prior/'answers.json')
    request,known = roster(bundle)
    need(bank.inspect(root,False)==card.prior.published(),'different camera bank')
    out.mkdir(parents=True)
    save(out/'reservation.json',request)
    rows = []
    with wire.worker(argv,timeout) as exchange:
        for k in request['issue']:
            line = packet(root,k)
            receipt = dict(question=k,packet=sha(line[:-1]))
            need(k not in known,'reissued decision')
            save(out/(k+'.sent'),receipt)
            reply = wire.parse_reply(exchange(line),k)
            row = dict(**receipt,answer=reply)
            save(out/(k+'.json'),row)
            rows.append(row)
    save(out/'answers.json',dict(plan=request['plan'],prior=bundle,rows=rows))
    return score(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    commands = ap.add_subparsers(dest='mode',required=True)
    commands.add_parser('freeze')
    for name in ('score','run'):
        cmd = commands.add_parser(name)
        cmd.add_argument('--pin',required=True)
        cmd.add_argument('--out',type=Path,required=True)
    cmd = commands.choices['run']
    cmd.add_argument('--bank',type=Path,required=True)
    cmd.add_argument('--reuse-actions',type=Path)
    cmd.add_argument('--same-supervisor',action='store_true')
    cmd.add_argument('--timeout',type=int,default=120)
    cmd.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    if a.mode=='freeze':
        print(commitment())
        return
    need(a.pin==commitment(),'incorrect contract')
    result = score(a.out) if a.mode=='score' else run(a.bank,a.out,a.worker,a.timeout,a.reuse_actions,a.same_supervisor)
    print(encode(result).decode())


if __name__=='__main__':
    main()
