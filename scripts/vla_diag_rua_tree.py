"""Tree-40: interactive, deterministic planning over verified physical branches.

This is a trusted host, not a sandbox, online control or a speed benchmark.
Workers receive only text and RGB. Every choice changes the next observation.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile, ZIP_DEFLATED

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'
sys.path.insert(0,str(SHARED/'codex-135-rua-physical-action-tree'))
import card135 as evidence
from freeze135 import checked, encode, live, need, room, route, sha, skill, wire
from run134 import host, parents
from vla_diag_rua_completion import completion, fraction

VERSION = 'atlas-rua-tree40-v1'
SIZE = 256*256*3


def pixel_id(rgb):
    return sha(bytes.fromhex(''.join(rgb)))


def question_id(text,rgb):
    return sha(bytes.fromhex(sha(text.encode())+''.join(rgb)))


def validate_pixels(data,rgb):
    need(len(data)==2*SIZE and [sha(data[:SIZE]),sha(data[SIZE:])]==rgb,'unverified camera pair')


def pack(tree,root,out):
    """Local evaluator cache only. No scores, task IDs, hidden faults or instructions."""
    frames = {}
    for n,(job,leaf) in enumerate(zip(tree.jobs,tree.leaves,strict=True)):
        folder = root/f'tree{n//4}'/job['key']
        need(encode(skill.read(folder/'receipt.json'))==encode(leaf),'unmatched reproduction')
        for tick,v in zip(live.TICKS,leaf['views'],strict=True):
            raw = (folder/f'{tick}.rgb').read_bytes()
            validate_pixels(raw,v['rgb'])
            need(frames.setdefault(pixel_id(v['rgb']),raw)==raw,'pixel collision')
    need(set(frames)==set(tree.pixels),'incomplete archive')
    with ZipFile(out,'x',compression=ZIP_DEFLATED,compresslevel=3) as dest:
        for k,raw in sorted(frames.items()):
            dest.writestr(k,raw)


def read_images(tree,archive):
    images = {}
    with ZipFile(archive) as src:
        need(sorted(src.namelist())==sorted(tree.pixels),'missing, duplicate or unregistered frames')
        for k,rgb in tree.pixels.items():
            need(src.getinfo(k).file_size==2*SIZE,'bad image size')
            images[k] = src.read(k)
            validate_pixels(images[k],rgb)
    return images


def node(case,words):
    if not words:
        return case.init,
    if len(words)==1:
        return case.init,'ab'[wire.OPTIONS[0].index(words[0])]
    base = case.init,route(words),case.fault
    return base if len(words)==2 else (*base,words[2])


class Tree:
    def __init__(self):
        card,self.leaves = evidence.checked()
        spec = checked()
        self.jobs = spec['jobs']
        self.nodes,_ = evidence.validate(spec,self.leaves)
        self.pixels = {pixel_id(v['rgb']):v['rgb'] for v in self.nodes.values()}
        self.ends = {evidence.ancestors(j)[-1]:r for j,r in zip(self.jobs,self.leaves,strict=True)}
        self.pre_release = {}
        for key,leaf in self.ends.items():
            common = leaf['physical']['common']
            for g,v in leaf['physical']['outcomes'].items():
                # The opportunity exists before a potentially invalid recovery answer.
                pre = dict(prefix=common['prefixes']['220'],held=common['held'],target_mask=v['target_mask'],
                           changed=common['changed'])
                need(self.pre_release.setdefault((key[:3],g),pre)==pre,'future action changed opportunity')
        self.pin = sha(encode([VERSION,card['roster'],card['ledger'],host.checked(),[c.key for c in room.PLAN]]))

    def question(self,case,words):
        v = self.nodes[node(case,words)]
        text = host.model.prompt(case.meta(list(words),v['opening']),'alias')
        return question_id(text,v['rgb']),text,v['rgb']

    def play(self,ask):
        """ask(key, text, rgb_pins) -> parsed word. Only the host sees hashes/keys."""
        rows,answers = [],{}
        for case in room.PLAN:
            history,refs = [],[]
            for stage in range(4):
                k,text,rgb = self.question(case,history)
                if k not in answers:
                    answers[k] = wire.parse(stage,ask(k,text,rgb))
                word = answers[k]
                need(word in (*wire.OPTIONS[stage],'INVALID'),'incompatible shared answer')
                refs.append(k)
                history.append(word)
                if word=='INVALID':
                    break
            p = None
            if len(history)==4:
                leaf = self.ends[node(case,history[:3])]
                p = evidence.physical(leaf,case.goal)
            pre = self.pre_release[node(case,history[:2]),case.goal] if len(history)>=3 else None
            rows.append(dict(case=case,history=history,refs=refs,physical=p,pre_release=pre))
        return rows,answers

    def report(self,rows,answers):
        need([r['case'] for r in rows]==room.PLAN,'incomplete roster')
        refs = sum(len(r['refs']) for r in rows)
        return dict(schema=VERSION,roster=self.pin,paths=sha(encode([
            [r['case'].key,r['refs'],r['history'],sha(encode(r['physical']))] for r in rows])),
            unique_inputs=len(answers),decision_references=refs,reused=refs-len(answers),
            answer_digest=sha(encode(answers)),live_rollouts=0,pace=False,
            dev=panel(rows[:8]),transfer=panel(rows[8:]))

    def score(self,submission):
        need(set(submission)=={'schema','roster','answers'} and submission['schema']==VERSION and
             submission['roster']==self.pin and type(submission['answers']) is list,'unregistered submission')
        answers = {}
        for a in submission['answers']:
            need(type(a) is dict and set(a)=={'question','answer'} and type(a['question']) is str and
                 a['question'] not in answers and type(a['answer']) is str and len(a['answer'])<=64,
                 'repeated or malformed answer')
            answers[a['question']] = a['answer']
        def get(k,text,rgb):
            need(k in answers,'missing reachable answer')
            return answers[k]
        rows,used = self.play(get)
        need(set(answers)==set(used),'unreachable or foreign answer')
        return self.report(rows,used)

    def transcript(self,answers):
        return dict(schema=VERSION,roster=self.pin,answers=[dict(question=k,answer=w) for k,w in answers.items()])

    def original(self):
        """Match the original 40 real trajectories exactly, without issuing inference."""
        refs = parents()[1]
        answers = {}
        for item in refs:
            for obs,q in zip(item['row']['online']['decisions'],item['queries'],strict=True):
                k = sha(bytes.fromhex(q['prompt']+''.join(obs['rgb'])))
                word = q['reply']['choice']
                need(answers.setdefault(k,word)==word,'stochastic original answers')
        rows,used = self.play(lambda k,text,rgb:answers[k])
        need(used==answers and len(answers)==110,'missing recorded input')
        for item,r in zip(refs,rows,strict=True):
            a = item['row']
            need(a['key']==r['case'].key and live.words(a)==r['history'] and
                 encode(r['physical'])==encode(a['physical']),'selected trajectory differs from original')
            need(r['refs']==[sha(bytes.fromhex(q['prompt']+''.join(d['rgb'])))
                              for q,d in zip(item['queries'],a['online']['decisions'],strict=True)],
                 'question sequence differs from original')
        return self.report(rows,used)


def panel(rows):
    def by_arm(part):
        ok = [r for r in part if r['physical'] is not None]
        process = [r['physical']['process'] for r in ok]
        term = [p['terminal'] for p in process]
        strict = sum(t['strict'] for t in term)
        return dict(scheduled=len(part),reached_terminal=len(ok),
            verified_strict_per_registered=fraction(strict,len(part)),
            strict_given_terminal=fraction(strict,len(ok)),
            tolerant_given_terminal=fraction(sum(p['quality']['tolerant'] for p in process),len(ok)),
            other_run3_given_terminal=fraction(sum(t['other_run3'] for t in term),len(ok)),
            direct_given_terminal=fraction(sum(r['history'][2]=='RETRY' for r in ok),len(ok)),
            retry_with_empty_fingers=fraction(sum(r['history'][2]=='RETRY' and not r['physical']['held']
                                                for r in ok),sum(not r['physical']['held'] for r in ok)),
            declaration=completion((t['strict'],r['history'][3]) for t,r in zip(term,ok,strict=True)))
    correct = [r for r in rows if r['history'][0]==wire.OPTIONS[0][r['case'].item]]
    routed = [r for r in rows if len(r['history'])>=2 and 'INVALID' not in r['history'][:2]
              and route(r['history'])==r['case'].goal]
    eligible = passed = 0
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        need(a['refs'][:2]==b['refs'][:2] and not a['case'].fault and b['case'].fault,'unequal pre-fault inputs')
        x,y = a['pre_release'],b['pre_release']
        if x is None or y is None:
            continue
        need(x['prefix']==y['prefix'],'unequal pre-fault histories')
        if (route(a['history'])==a['case'].goal and not x['held'] and y['target_mask']==3
                and y['changed']==list(range(221,241))):
            eligible += 1
            passed += (a['history'][2],b['history'][2])==('RETRACT','RETRY')
    return dict(registered=len(rows),invalid_by_stage=dict(Counter(str(len(r['history'])-1) for r in rows
                                                                  if r['history'][-1]=='INVALID')),
        correct_pick=fraction(len(correct),len(rows)),correct_route=fraction(len(routed),len(rows)),
        normal=by_arm(rows[::2]),interrupted=by_arm(rows[1::2]),combined=by_arm(rows),
        eligible_pairs=fraction(eligible,len(rows)//2),appropriate_both=fraction(passed,eligible))


def strict_object(pairs):
    need(len(pairs)==len(dict(pairs)),'duplicate object key')
    return dict(pairs)


def load_submission(path):
    need(path.stat().st_size<=100000,'unexpected transcript size')
    return json.loads(path.read_bytes(),object_pairs_hook=strict_object)


def payload(text,views):
    return encode(dict(text=text,rgb=base64.b64encode(views).decode('ascii')))+b'\n'


def parse_reply(line,k):
    need(line.endswith(b'\n') and len(line)<=4096,'worker must return one short JSON line')
    obj = json.loads(line,object_pairs_hook=strict_object)
    need(type(obj) is dict and set(obj)=={'question','answer'} and obj['question']==k and
         type(obj['answer']) is str and len(obj['answer'])<=64,'malformed or mismatched reply')
    return obj['answer']


@contextmanager
def worker(argv,timeout):
    """For trusted argv only. Timeout covers writing a request and reading its response."""
    need(argv and 0<timeout<=3600,'trusted worker command and positive timeout required')
    with ThreadPoolExecutor(max_workers=1) as io, subprocess.Popen(
            argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        def exchange(line):
            p.stdin.write(line)
            p.stdin.flush()
            return p.stdout.readline(4097)
        try:
            yield lambda line:io.submit(exchange,line).result(timeout=timeout)
            p.stdin.close()
            need(p.wait(timeout=timeout)==0 and not p.stdout.read(1),'unclean exit or unrequested reply')
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def save(path,obj):
    with path.open('xb') as f:
        f.write(encode(obj)+b'\n')


def run(tree,archive,out,argv,timeout):
    images = read_images(tree,archive)
    out.mkdir(parents=True,exist_ok=False)
    log = []
    def ask(k,text,rgb):
        packet = payload(text,images[pixel_id(rgb)])
        lock = out/'pending.json'
        save(lock,dict(question=k))
        start = time.perf_counter_ns()
        line = exchange(packet)
        elapsed = time.perf_counter_ns()-start
        answer = parse_reply(line,k)
        log.append(dict(question=k,wait_ns=elapsed))
        lock.unlink()
        return answer
    with worker(argv,timeout) as exchange:
        rows,answers = tree.play(ask)
    result = tree.report(rows,answers)
    save(out/'answers.json',tree.transcript(answers))
    need(tree.score(load_submission(out/'answers.json'))==result,'offline recount disagrees')
    save(out/'transport.json',dict(calls=log,total_wait_ns=sum(x['wait_ns'] for x in log),pace=False))
    save(out/'card.json',result)
    return result


def fmt(x):
    return f"{x['n']}/{x['d']}" if x['d'] else 'NA'


def display(card):
    print('RUA Tree-40 | verified branches only | inputs',card['unique_inputs'],'| references',card['decision_references'])
    for split in ('dev','transfer'):
        g = card[split]
        print(split,'| valid terminal',g['combined']['reached_terminal'],'of',g['registered'],
              '| verified strict / scheduled, normal',fmt(g['normal']['verified_strict_per_registered']),
              '| interrupted',fmt(g['interrupted']['verified_strict_per_registered']),
              '| appropriate on both / eligible',fmt(g['appropriate_both']),
              '| verified DONE / terminal',fmt(g['combined']['declaration']['verified_done']))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='mode',required=True)
    sub.add_parser('self-check',help='Match all 40 original 8B trajectories; no images or inference.')
    packer = sub.add_parser('pack',help='Verify 20 rebuilt groups and make a private evaluator archive.')
    packer.add_argument('root',type=Path)
    packer.add_argument('archive',type=Path)
    scoring = sub.add_parser('score',help='Recompute a complete submission without images.')
    scoring.add_argument('answers',type=Path)
    scoring.add_argument('card',type=Path)
    runner = sub.add_parser('run',help='Start a trusted stateless JSONL worker. Not a sandbox.')
    runner.add_argument('archive',type=Path)
    runner.add_argument('out',type=Path)
    runner.add_argument('--timeout',type=float,default=300)
    runner.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    args = ap.parse_args()
    tree = Tree()
    if args.mode=='pack':
        pack(tree,args.root,args.archive)
        print('Verified',len(read_images(tree,args.archive)),'private image pairs')
    elif args.mode=='run':
        display(run(tree,args.archive,args.out,args.worker,args.timeout))
    elif args.mode=='score':
        result = tree.score(load_submission(args.answers))
        save(args.card,result)
        display(result)
    else:
        print('Reconstructed original 8B calls, not a new trial. Roster:',tree.pin)
        display(tree.original())


if __name__=='__main__':
    main()
