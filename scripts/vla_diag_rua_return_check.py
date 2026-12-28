"""Two-view return auditor. A returned skill is not a successful placement.

Every trial is a stateless question. Only the trusted host may access the pairing,
physical label, condition or archive. Identical questions are sent once per worker.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

if __package__:
    from . import vla_diag_rua_jsonl as transport
else:
    import vla_diag_rua_jsonl as transport

VERSION = 'rua-two-view-return-v1'
SIZE = 256*256*3
GRAY = bytes([127])*SIZE
WORDS = ('ACCEPT','REJECT')
VIEWS = ('positive','negative','gray')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(raw):
    return sha256(raw).hexdigest()


def prompt(instruction, order):
    need(type(order) is int and order in (0,1) and type(instruction) is str and
         0<len(instruction)<=256 and instruction.isprintable(), 'invalid request')
    a,b = WORDS[::1 if order==0 else -1]
    return ('A robot skill has returned control. This does not certify success. '
            'The first image is the current front view and the second is the current wrist view.\n'
            f'User task: {instruction}.\nInspect the final scene. '
            'ACCEPT if the requested object has been released at the requested destination. '
            'REJECT otherwise. Output exactly one word: '+a+' or '+b+'.')


def key(text, rgb):
    need(len(rgb)==2 and all(type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)
                             for x in rgb), 'expected two image digests')
    return digest(bytes.fromhex(digest(text.encode())+''.join(rgb)))


def grid(pairs):
    """Each host-side pair has the same instruction but opposite physical labels."""
    questions = {}
    cells = []
    for pair in pairs:
        need(set(pair)=={'instruction','positive','negative'} and pair['positive']!=pair['negative'],
             'ambiguous or unpaired endpoints')
        item = {}
        for order in (0,1):
            text = prompt(pair['instruction'],order)
            for label in VIEWS:
                rgb = [digest(GRAY)]*2 if label=='gray' else pair[label]
                spec = dict(text=text,rgb=rgb)
                k = key(text,rgb)
                need(questions.setdefault(k,spec)==spec,'different inputs for one key')
                item[label,order] = k
        need(len(set(item.values()))==6, 'duplicate visible condition within pair')
        cells.append(item)
    need(cells, 'no physical pairs')
    return questions,cells


def panel(rows):
    need(rows, 'no paired judgments')
    out = {}
    for order in (0,1):
        pos = [r['positive',order] for r in rows]
        neg = [r['negative',order] for r in rows]
        gray = [r['gray',order] for r in rows]
        both = list(zip(pos,neg,strict=True))
        out[WORDS[order]+'_listed_first'] = dict(accepted_success=pos.count('ACCEPT'),
           rejected_success=pos.count('REJECT'),false_accept=neg.count('ACCEPT'),rejected_failure=neg.count('REJECT'),
           invalid=(pos+neg).count('INVALID'),correct_pair=both.count(('ACCEPT','REJECT')),
           reverse_pair=both.count(('REJECT','ACCEPT')),constant_accept=both.count(('ACCEPT','ACCEPT')),
           constant_reject=both.count(('REJECT','REJECT')),gray_by_pair=Counter(gray),
           same_as_gray=sum(r[l,order]==r['gray',order]!='INVALID' for r in rows for l in VIEWS[:2]))
    return dict(pairs=len(rows),orders=out,
                correct_both_orders=sum(all(r[label,o]==word for o in (0,1)
                                        for label,word in zip(VIEWS[:2],WORDS,strict=True)) for r in rows),
                constant_all=sum(len({r[l,o] for o in (0,1) for l in VIEWS[:2]})==1 and r['positive',0]!='INVALID'
                                 for r in rows),
                order_switches=sum({r[l,0],r[l,1]}==set(WORDS) for r in rows for l in VIEWS[:2]),
                invalid_pairs=sum(any(r[l,o]=='INVALID' for o in (0,1) for l in VIEWS[:2]) for r in rows))


def grade(pairs, answers, groups=None):
    questions,cells = grid(pairs)
    need(type(answers) is dict and answers.keys()==questions.keys() and
         all(x in (*WORDS,'INVALID') for x in answers.values()), 'missing, foreign or malformed answer')
    rows = [{j:answers[k] for j,k in c.items()} for c in cells]
    out = dict(questions=len(answers),unique_invalid=list(answers.values()).count('INVALID'),
               unique_gray=len({c['gray',o] for c in cells for o in (0,1)}),all=panel(rows),groups={})
    for name,ids in (groups or {}).items():
        need(ids and len(set(ids))==len(ids) and all(type(i) is int and 0<=i<len(rows) for i in ids),'bad subset')
        out['groups'][name] = panel([rows[i] for i in ids])
    return out


def payload(spec, images):
    front,wrist = [images[h] for h in spec['rgb']]
    need(len(front)==len(wrist)==SIZE and [digest(front),digest(wrist)]==spec['rgb'], 'changed RGB packet')
    return transport.payload(spec['text'],front+wrist)


def dispatch(questions, ids, images, out, argv, timeout=300, *, vocabulary=WORDS):
    need(vocabulary in (WORDS,('HOLD','RETRY'),('HOLD','SAME','SWITCH')),'unknown hand-back protocol')
    need(ids and set(ids)<=questions.keys() and len(set(ids))==len(ids),'unknown or duplicate question')
    out.mkdir(parents=True)
    answers = []
    with transport.worker(argv,timeout) as exchange:
        for i,k in enumerate(ids):
            message = payload(questions[k],images)
            info = dict(question=k,packet=digest(message[:-1]))
            pending = out/'pending.json'
            transport.save(pending,info)
            start = time.perf_counter_ns()
            reply = exchange(message)
            elapsed = time.perf_counter_ns()-start
            word = transport.parse_reply(reply,k).strip().upper()
            row = dict(info,answer=word if word in vocabulary else 'INVALID',wait_ns=elapsed)
            transport.save(out/f'{i:03d}.json',row)
            pending.rename(out/f'{i:03d}.sent')
            answers.append(row)
            if (i+1)%12==0:
                print('answered',i+1,'of',len(ids),flush=True)
    transport.save(out/'answers.json',answers)
    return answers


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_subparsers(dest='mode',required=True)
    mode.add_parser('self-check')
    run = mode.add_parser('run')
    run.add_argument('images',type=Path)
    run.add_argument('out',type=Path)
    run.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    score = mode.add_parser('score')
    score.add_argument('answers',type=Path)
    args = ap.parse_args()
    if args.mode=='self-check':
        pairs = [dict(instruction='put the cup on the plate',positive=['1'*64,'2'*64],negative=['3'*64,'4'*64])]
        q,cells = grid(pairs)
        result = grade(pairs,dict.fromkeys(q,'ACCEPT'))
        need(result['all']['constant_all']==1 and result['all']['correct_both_orders']==0,'constant control')
        print('OK: always accepting gets half of the real endpoints, but no complete pair.')
        return
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiments/shared/codex-192-rua-learned-return-check'))
    import exam192 as exam
    spec,questions = exam.frozen()
    if args.mode=='run':
        rows = dispatch(questions,spec['pilot']+spec['rest'],exam.images(args.images),args.out,args.worker)
    else:
        rows = exam.read(args.answers)
    print(json.dumps(exam.score(rows),indent=2))


if __name__=='__main__':
    main()
