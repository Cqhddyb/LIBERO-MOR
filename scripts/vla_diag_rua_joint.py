"""One deterministic text/RGB worker, two separately scored RUA panels. Not a sandbox or a Pace test."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import time

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'
sys.path.insert(0,str(SHARED/'codex-138-rua-missing-aperture'))
import card138 as fixed
from card138 import encode, need, sha, tree, wire, x

VERSION = 'rua-tree40-feedback-141-v1'
ROSTER = sha(encode([VERSION,x.e.ROSTER,x.PIN]))


def panel(ask):
    """Ask each exact visible question once, even if both panels require it."""
    bank = x.e.bank()
    rows,used = bank.play(ask)
    routed = bank.report(rows,used)
    routed_inputs = bank.transcript(used)
    need(bank.score(routed_inputs)==routed,'routed check disagrees')
    spec,texts = x.checked()
    shared = set(used).intersection(spec['inputs'])
    # Every intersection must occur at the third decision on the same visible packet.
    for row in rows:
        for stage,k in enumerate(row['refs']):
            if k in shared:
                need(stage==2 and spec['inputs'][k]['mode']=='intact','stage or input collision')
    supplied = {}
    for k,entry in spec['inputs'].items():
        need(k==tree.question_id(texts[k],entry['rgb']),'changed evidence key')
        supplied[k] = used[k] if k in shared else wire.parse(2,ask(k,texts[k],entry['rgb']))
    fixed_inputs = dict(roster=x.PIN,answers=supplied)
    feedback = fixed.score(fixed_inputs)
    answers = {**used,**supplied}
    combined = dict(schema=VERSION,roster=ROSTER,answers=answers)
    n = routed['decision_references']+feedback['references']
    accounting = dict(distinct=len(answers),references=n,reused=n-len(answers),intersection=len(shared),
                      additional_feedback=len(supplied)-len(shared),pace=False,new_rollouts=0)
    card = dict(schema=VERSION,roster=ROSTER,submission=sha(encode(combined)),accounting=accounting,
                routed=routed,supplied=feedback)
    return combined,card,routed_inputs,fixed_inputs


def score(doc):
    need(type(doc) is dict and set(doc)=={'schema','roster','answers'} and doc['schema']==VERSION
         and doc['roster']==ROSTER and type(doc['answers']) is dict,'foreign submission')
    choices = doc['answers']
    def read(k,text,rgb):
        need(k in choices and type(choices[k]) is str,'missing or malformed answer')
        return choices[k]
    canonical,card,_,_ = panel(read)
    need(canonical==doc,'unrequested or noncanonical answer; use INVALID for an unknown choice')
    return card


def packet(text,rgb,images):
    gray = sha(x.f.GRAY)
    if rgb==[gray,gray]:
        data = x.f.GRAY*2
    else:
        data = images[tree.pixel_id(rgb)]
    tree.validate_pixels(data,rgb)
    return tree.payload(text,data)


def run(archive,out,argv,timeout):
    need(not out.exists(),'use a fresh evaluator directory')
    images = tree.read_images(x.e.bank(),archive)
    out.mkdir(parents=True)
    receipts = out/'receipts'
    receipts.mkdir()
    order = []
    def ask(k,text,rgb):
        need(k not in order and k==tree.question_id(text,rgb),'duplicate or unbound question')
        line = packet(text,rgb,images)
        pending = out/'pending.json'
        tree.save(pending,dict(question=k))
        start = time.perf_counter_ns()
        reply = exchange(line)
        duration = time.perf_counter_ns()-start
        word = tree.parse_reply(reply,k)
        tree.save(receipts/f'{len(order):03d}.json',dict(question=k,packet=sha(line[:-1]),wait_ns=duration))
        order.append(k)
        pending.unlink()
        return word
    with tree.worker(argv,timeout) as exchange:
        combined,card,routed,frozen = panel(ask)
    need(order==list(combined['answers']) and score(combined)==card,'different execution and scoring paths')
    for name,doc in (('answers',combined),('routed',routed),('supplied',frozen),('card',card)):
        tree.save(out/(name+'.json'),doc)
    records = [tree.skill.read(receipts/f'{i:03d}.json') for i in range(len(order))]
    tree.save(out/'finished.json',dict(submission=card['submission'],transport=sha(encode(records)),
                                       total_wait_ns=sum(r['wait_ns'] for r in records),pace=False))
    return card


def verify(out,archive=None):
    need(not (out/'pending.json').exists() and (out/'finished.json').is_file(),'unresolved or unfinished worker')
    data = tree.load_submission(out/'answers.json')
    scored = score(data)
    records = [tree.skill.read(p) for p in sorted((out/'receipts').glob('*.json'))]
    images = tree.read_images(x.e.bank(),archive) if archive is not None else None
    def recorded(k,text,rgb):
        i = len(seen)
        need(i<len(records),'missing record')
        r = records[i]
        need(set(r)=={'question','packet','wait_ns'} and k==r['question'] and type(r['wait_ns']) is int
             and r['wait_ns']>0 and type(r['packet']) is str and re.fullmatch('[0-9a-f]{64}',r['packet']),'invalid transport record')
        if images is not None:
            need(r['packet']==sha(packet(text,rgb,images)[:-1]),'wrong sensor packet')
        seen.append(k)
        return data['answers'][k]
    seen = []
    _,card,routed,supplied = panel(recorded)
    need(len(seen)==len(records) and encode(scored)==encode(card)==encode(tree.skill.read(out/'card.json')) and
         encode(routed)==encode(tree.skill.read(out/'routed.json')) and
         encode(supplied)==encode(tree.skill.read(out/'supplied.json')),
         'changed subpanel or unrequested response')
    done = tree.skill.read(out/'finished.json')
    expected = dict(submission=card['submission'],transport=sha(encode(records)),
                    total_wait_ns=sum(r['wait_ns'] for r in records),pace=False)
    need(encode(done)==encode(expected),'changed execution summary')
    return card


def display(card):
    print('RUA joint | one stateless worker |',card['accounting'])
    tree.display(card['routed'])
    for mode,r in card['supplied']['transfer']['arms'].items():
        print('supplied transfer',mode,'| distinct inputs',r['distinct_inputs'],'| appropriate pair',
              tree.fmt(r['appropriate_both']),'| blocked strict given action',tree.fmt(r['blocked']['strict']))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='mode',required=True)
    sub.add_parser('self-check',help='protocol check only: abstain on all queries, without a worker or images')
    test = sub.add_parser('run',help='new trusted, stateless JSONL worker; use an isolated environment')
    test.add_argument('archive',type=Path)
    test.add_argument('out',type=Path)
    test.add_argument('--timeout',type=float,default=300)
    test.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    offline = sub.add_parser('score',help='recount a single transcript, no worker or images')
    offline.add_argument('answers',type=Path)
    offline.add_argument('out',type=Path)
    local = sub.add_parser('verify',help='check a complete session including transport; optionally bind image bytes')
    local.add_argument('out',type=Path)
    local.add_argument('--archive',type=Path)
    a = ap.parse_args()
    if a.mode=='run':
        report = run(a.archive,a.out,a.worker,a.timeout)
    elif a.mode=='score':
        report = score(tree.load_submission(a.answers))
        tree.save(a.out,report)
    elif a.mode=='verify':
        report = verify(a.out,a.archive)
    else:
        doc,report,_,_ = panel(lambda *_:'INVALID')
        need(score(doc)==report,'self-check failed')
        print('Abstention control only: no physical outcomes are assigned to invalid actions.')
    display(report)


if __name__=='__main__':
    main()
