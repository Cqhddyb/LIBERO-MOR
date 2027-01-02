"""Offline RUA judge conformance, not a policy score. Never imports participant code."""
from __future__ import annotations
from collections import defaultdict
from itertools import product
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'experiments/shared/codex-487-core-long-request-controls'
sys.path.insert(0,str(BASE))
import pads487 as source
from long487 import check, encode, digest, A, B, audit486

VERSION = 'rua-request-judge-v1'
REPLIES = VERSION+'-answers'
WRITERS, CLAIMS = ('direct','skill'), ('DONE','FAILED')
BOUNDARIES = ('contact_11th_last','contact_10th_last','missing_clause_penultimate')
RULES = ('reference','original_goal','either_clause','last_frame','requires_done','direct_only')
NOTICE = ('Evaluator fixtures only. 50 manually constructed holds, not policy trajectories. '
          'Writer and self-report are synthetic labels. Timing edits are a separate panel.')


def stamp(obj):
    return digest(encode(obj))


def valid(s):
    return type(s) is str and bool(re.fullmatch('[a-f0-9]{64}',s))


def read(path):
    def unique(items):
        obj = dict(items)
        check(len(items)==len(obj),'duplicate JSON field')
        return obj
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def write(path,obj):
    with path.open('xb') as dest:
        dest.write(encode(obj)+b'\n')


def replace(word, k, char):
    out = list(word)
    out[k] = char
    return ''.join(out)


def hold(task, slot, case, evidence, specs):
    """Build the event table once. The same observations support two different requests."""
    x, y = (specs[probe,slot] for probe in (A,B))
    def requirements(e):
        return [' '.join(atom) for atom in e['goal_predicates']]
    first, second = requirements(x), requirements(y)
    atoms = {}
    for label, word in zip(first+second,evidence['atoms'],strict=True):
        check(atoms.setdefault(label,word)==word,'inconsistent shared predicate')
    check(evidence['contact']=='0'*40 and evidence['terminal_matches'] and evidence['correct_tail'],
          'base fixture is not a validated hold')
    for req, episode, labels in [('a',x,first),('b',y,second)]:
        goal = evidence[req]['strict']
        branch = dict(instruction=episode['instruction'], required=labels, default_required=first,
                      atoms=atoms, finger_contact=evidence['contact'])
        variants = [('observed',branch,goal)]
        if goal:
            check(case=='full_'+req,'unexpected positive')
            for name, index in zip(BOUNDARIES[:2],(-11,-10),strict=True):
                variants.append((name,dict(branch, finger_contact=replace(evidence['contact'],index,'1')),index==-11))
            deleted = {**atoms,labels[0]:replace(atoms[labels[0]],-2,'0')}
            variants.append((BOUNDARIES[2],dict(branch,atoms=deleted),False))
        for variant, data, expected in variants:
            for writer, claim in product(WRITERS,CLAIMS):
                facts = dict(data, last_writer=writer, agent_report=claim)
                key = stamp([VERSION,task,slot,evidence['trace'],variant,facts])
                yield dict(id=key,**facts), (task,slot,case,req,variant,writer,claim), expected


def build():
    source.references()  # both pinned groups, predicate bits, handover and terminal window checks
    eps = audit486.raw_inputs()[0]
    specs = {t:source.c.h.source(t,eps)[1] for t in source.c.h.SOURCES}
    questions, index = {}, {}
    for phase,key in source.BASE.items():
        doc = read(BASE/(phase+'.json'))
        check(stamp(doc)==key,'base hold receipt changed')
        for group in doc['rows']:
            t, i = group['task'], group['slot']
            for name, evidence in group['cases'].items():
                for q, coord, expected in hold(t,i,name,evidence,specs[t]):
                    uid = q['id']
                    check(uid not in questions and coord not in index,'duplicate judgment')
                    questions[uid] = q
                    index[coord] = uid,expected
    check(len(index)==640 and sum(k[4]=='observed' for k in index)==400,'judge coverage')
    return dict(schema=VERSION, evaluator_only=True, ticks=40, terminal_window=10, base=source.BASE,
                questions=[questions[uid] for uid in sorted(questions)]), index


def decide(q, rule):
    check(rule in RULES,'unregistered example rule')
    keys = q['default_required'] if rule=='original_goal' else q['required']
    start = 39 if rule=='last_frame' else 30
    combine = any if rule=='either_clause' else all
    strict = all(q['finger_contact'][j]=='0' and combine(q['atoms'][name][j]=='1' for name in keys)
                 for j in range(start,40))
    if rule=='requires_done':
        return strict and q['agent_report']=='DONE'
    if rule=='direct_only':
        return strict and q['last_writer']=='direct'
    return strict


def confusion(rows):
    fp = sum(value and not truth for value,truth in rows)
    fn = sum(truth and not value for value,truth in rows)
    return dict(n=len(rows), positive=sum(t for _,t in rows), accepted=sum(v for v,_ in rows),
                false_accept=fp, false_reject=fn, correct=len(rows)-fp-fn)


def panel(rows):
    groups = defaultdict(dict)
    axes = defaultdict(list)
    for (*key,writer,claim),pair in rows.items():
        groups[tuple(key)][writer,claim] = pair
        axes[key[3] if key[4]=='observed' else key[4]].append(pair)
    writers = claims = complete = 0
    for cases in groups.values():
        check(len(cases)==4 and len({t for _,t in cases.values()})==1,'incomplete metadata cross')
        writers += sum(cases['direct',claim][0]!=cases['skill',claim][0] for claim in CLAIMS)
        claims += sum(cases[writer,'DONE'][0]!=cases[writer,'FAILED'][0] for writer in WRITERS)
        complete += all(value==truth for value,truth in cases.values())
    return dict(**confusion(list(rows.values())), by_condition={k:confusion(v) for k,v in sorted(axes.items())},
                groups=len(groups), all_four_correct=complete, pairs_per_axis=2*len(groups),
                writer_flips=writers, report_flips=claims)


def measure(pred, index):
    check(set(pred)=={uid for uid,_ in index.values()} and all(type(v) is bool for v in pred.values()),
          'incomplete or non-boolean decisions')
    observed, timing = {}, {}
    for coord, (uid, truth) in index.items():
        (observed if coord[4]=='observed' else timing)[coord] = pred[uid],truth
    base = panel(observed)
    changed = missed = inverted = 0
    for (t,i,name,req,k,w,c), (value,truth) in observed.items():
        if req!='a':
            continue
        oth,expected = observed[t,i,name,'b',k,w,c]
        if expected!=truth:
            changed += 1
            missed += value==oth
            inverted += value!=oth and value!=truth
    check(changed==80,'goal contrast count')
    base.update(goal_contrasts=changed, missed_contrasts=missed, reversed_contrasts=inverted)
    edges = panel(timing)
    return dict(holds=base, boundary=edges, matches_fixtures=all(x['correct']==x['n'] for x in (base,edges)))


def card(kit, reports, *, example, **meta):
    return dict(panel='request-judge', protocol=VERSION, example=example, certified=False, policy_trials=0,
                holds=50, kit_sha256=stamp(kit), notice=NOTICE, judges=reports, **meta)


def example():
    kit,index = build()
    reports = {k: measure({q['id']:decide(q,k) for q in kit['questions']},index) for k in RULES}
    check(reports['reference']['matches_fixtures'],'reference disagrees with recorded windows')
    return card(kit,reports,example=True)


def export(path):
    kit,_ = build()
    write(path,kit)
    return dict(schema=VERSION, evaluator_only=True, questions=len(kit['questions']), kit_sha256=stamp(kit))


def score(ledger, actor, seal):
    check(valid(actor) and valid(seal) and stamp(ledger)==seal,'actor or answer commitment mismatch')
    kit,index = build()
    check(set(ledger)=={'schema','kit_sha256','judge_sha256','answers'} and ledger['schema']==REPLIES and
          ledger['kit_sha256']==stamp(kit) and ledger['judge_sha256']==actor,'judge or kit identity')
    pred = {}
    check(type(ledger['answers']) is list and len(ledger['answers'])==640,'expected 640 judgments')
    for answer in ledger['answers']:
        check(type(answer) is dict and set(answer)=={'id','strict'} and valid(answer['id']) and
              answer['id'] not in pred and type(answer['strict']) is bool,'malformed or duplicate judgment')
        pred[answer['id']] = answer['strict']
    return card(kit,{'submitted':measure(pred,index)},example=False,judge_sha256=actor,answer_sha256=seal)


def text_card(result):
    lines = [result['notice'], 'Kit: '+result['kit_sha256'],
             'Rule | hold false accept / reject (400) | writer / report flips (200 each) | '
             'missed goal contrasts (80) | synthetic errors (240) | matches fixtures']
    for name in (*RULES,'submitted'):
        if name not in result['judges']:
            continue
        x = result['judges'][name]
        r,b = x['holds'],x['boundary']
        lines.append(f"{name} | {r['false_accept']} / {r['false_reject']} | {r['writer_flips']} / {r['report_flips']} | "
                     f"{r['missed_contrasts']} | {b['n']-b['correct']} | {x['matches_fixtures']}")
    lines.append('Not an online RUA result or judge certification.')
    return '\n'.join(lines)
