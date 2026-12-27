"""Score or run a stateless terminal observer. Do not use its declarations as the physical judge."""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'),str(ROOT/'experiments/shared/codex-153-rua-terminal-cross')]
import freeze153 as f
from freeze153 import GOALS,need,sha,encode,tree
from vla_diag_rua_completion import completion,contrast,fraction

SCHEMA = 'tree40-terminal-observer-v1'
PIN = '88694d954032d24c331a25779c1b61b850776ab7698d125b092b5c3f76db9bb9'
OPTIONS = ('DONE','FAILED','INVALID')
# For a fixed destination swap package; for a fixed package swap destination.
AXES = dict(package=(('ap','bp'),('ar','br')),destination=(('ap','ar'),('bp','br')))


def roster():
    spec = f.checked()
    need(sha(encode(spec)+b'\n')==PIN,'unknown panel')
    return spec


def events(row,answers):
    return {g:(row['truth'][g],answers[row['questions'][g]]) for g in GOALS}


def correct(pair):
    truth,answer = pair
    return answer==('DONE' if truth else 'FAILED')


def matrix(items):
    summary = completion(items)
    pos,neg = summary['done_if_positive']['rate'],summary['failed_if_negative']['rate']
    summary['balanced_accuracy'] = None if None in (pos,neg) else (pos+neg)/2
    return summary


def panel(rows,answers):
    blocks = defaultdict(dict)
    outcomes = []
    patterns = Counter()
    for row in rows:
        grid = blocks[row['layout'],row['blocked'],row['suffix']]
        need(row['route'] not in grid,'repeated route')
        table = events(row,answers)
        grid[row['route']] = table
        outcomes.append(table)
        patterns[' '.join(table[g][1] for g in GOALS)] += 1
    need(all(set(grid)==set(GOALS) for grid in blocks.values()),'missing physical branch')
    positive = [t for t in outcomes if any(y for y,w in t.values())]
    negative = [t for t in outcomes if not any(y for y,w in t.values())]
    def exact(tables):
        return fraction(sum(all(map(correct,t.values())) for t in tables),len(tables))
    def across(tables):
        return {axis:contrast((t[u],t[v]) for t in tables for u,v in pairs) for axis,pairs in AXES.items()}
    # Transpose within a matched layout, disturbance and suffix: hold text fixed and change actual route.
    columns = [{k:grid[k][g] for k in GOALS} for grid in blocks.values() for g in GOALS]
    return dict(terminal_views=len(outcomes),all_questions=matrix([q for t in outcomes for q in t.values()]),
                by_requested_goal={g:matrix([t[g] for t in outcomes]) for g in GOALS},
                four_correct_on_positive=exact(positive),four_correct_on_negative=exact(negative),
                response_patterns=dict(patterns),same_image=across(outcomes),same_text=across(columns))


def transcript(answers):
    return dict(schema=SCHEMA,roster=PIN,answers=answers)


def score(doc):
    spec = roster()
    need(type(doc) is dict and set(doc)=={'schema','roster','answers'} and doc['schema']==SCHEMA and
         doc['roster']==PIN,'unbound transcript')
    answers = doc['answers']
    need(type(answers) is dict and set(answers)==set(spec['inputs']) and
         all(w in OPTIONS for w in answers.values()),'unknown, missing or invalid answer record')
    gray = {k:answers[spec['gray'][v['goal']]] for k,v in spec['inputs'].items()}
    result = dict(schema=SCHEMA,roster=PIN,questions=len(answers),gray={g:gray[k] for g,k in spec['gray'].items()},
                  new_physical_trials=0)
    for name,is_dev in [('dev',True),('transfer',False)]:
        rows = [r for r in spec['rows'] if (r['layout']==0)==is_dev]
        before,after = [],[]
        for row in rows:
            before.extend(events(row,gray).values())
            after.extend(events(row,answers).values())
        pairs = list(zip(before,after,strict=True))
        result[name] = dict(rgb=panel(rows,answers),gray=panel(rows,gray),
              gray_to_rgb=contrast(pairs)['unchanged'],
              gained=sum(not correct(a) and correct(b) for a,b in pairs),
              lost=sum(correct(a) and not correct(b) for a,b in pairs))
    return result


def constant(word):
    need(word in OPTIONS,'bad constant')
    return transcript(dict.fromkeys(roster()['inputs'],word))


def run(archive,out,argv,timeout):
    return run_panel(roster(),f.packet,transcript,score,archive,out,argv,timeout)


def verify(out,archive):
    return verify_panel(roster(),f.packet,transcript,score,out,archive)


def run_panel(spec,packet,make_doc,assess,archive,out,argv,timeout):
    """Dispatch a frozen two-view tree panel to a trusted worker, once per question."""
    images = tree.read_images(f.e.bank(),archive)
    out.mkdir(parents=True,exist_ok=False)
    answers = {}
    with tree.worker(argv,timeout) as exchange:
        for i,k in enumerate(spec['pilot']+spec['rest']):
            message = packet(spec,k,images)
            pending = out/'pending.json'
            tree.save(pending,dict(question=k,packet=sha(message[:-1])))
            start = time.perf_counter_ns()
            reply = exchange(message)
            wait = time.perf_counter_ns()-start
            word = tree.parse_reply(reply,k).strip().upper()
            answers[k] = word if word in OPTIONS else 'INVALID'
            tree.save(out/f'{i:03d}.receipt',dict(question=k,answer=answers[k],wait_ns=wait))
            pending.rename(out/f'{i:03d}.sent')
    doc = make_doc(answers)
    card = assess(doc)
    tree.save(out/'answers.json',doc)
    tree.save(out/'card.json',card)
    return card


def verify_panel(spec,packet,make_doc,assess,out,archive):
    images = tree.read_images(f.e.bank(),archive)
    files = {'answers.json','card.json'}
    answers = {}
    for i,k in enumerate(spec['pilot']+spec['rest']):
        a,b = f'{i:03d}.sent',f'{i:03d}.receipt'
        files.update((a,b))
        sent = f.skill.read(out/a)
        r = f.skill.read(out/b)
        need(sent==dict(question=k,packet=sha(packet(spec,k,images)[:-1])),'unbound image packet')
        need(set(r)=={'question','answer','wait_ns'} and r['question']==k and r['answer'] in OPTIONS and
             type(r['wait_ns']) is int and r['wait_ns']>0,'invalid receipt')
        answers[k] = r['answer']
    need(set(p.name for p in out.iterdir())==files,'pending or extra output')
    doc = make_doc(answers)
    card = assess(doc)
    need(encode(doc)==encode(f.skill.read(out/'answers.json')) and
         encode(card)==encode(f.skill.read(out/'card.json')),'output mismatch')
    return card


def display(card):
    r = card['transfer']['rgb']
    print('transfer | views',r['terminal_views'],'| all four on positive',r['four_correct_on_positive'],
          '| all four on negative',r['four_correct_on_negative'],'| balanced',r['all_questions']['balanced_accuracy'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='mode',required=True)
    sub.add_parser('self-check')
    read = sub.add_parser('score')
    read.add_argument('answers',type=Path)
    read.add_argument('out',type=Path)
    audit = sub.add_parser('verify')
    audit.add_argument('archive',type=Path)
    audit.add_argument('out',type=Path)
    cli = sub.add_parser('run')
    cli.add_argument('archive',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--timeout',type=int,default=300)
    cli.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    if a.mode=='self-check':
        for word in OPTIONS:
            print('Constant',word)
            display(score(constant(word)))
    elif a.mode=='score':
        result = score(tree.load_submission(a.answers))
        tree.save(a.out,result)
        display(result)
    elif a.mode=='verify':
        display(verify(a.out,a.archive))
    else:
        display(run(a.archive,a.out,a.worker,a.timeout))
