"""Offer the *same observed hand-back* under three headings. Never infer a new upstream policy score."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam276 as m
from exam276 import ARMS, MODES, tree, need, policy
import vla_diag_rua_handback_header as metrics

SPLITS = ('dev','transfer')


def visible(split,include_current):
    for r in m.trials(split):
        if include_current:
            yield r,'current',r['base'],r['text']
        for arm in ARMS[1:]:
            text = m.edit(r['text'],arm)
            yield r,arm,tree.question_id(text,r['rgb']),text


def validate(split,answers,include_current):
    expected = {k for r,arm,k,t in visible(split,include_current)}
    need(expected==set(answers) and all(x in ('RETRACT','RETRY','INVALID') for x in answers.values()),
         'incomplete hand-backs or unrecognized action')


def pair(bank,rows):
    (x,u),(y,v) = rows
    a,b = x['case'],y['case']
    need((a.init,a.item,a.switch)==(b.init,b.item,b.switch) and x['hist']==y['hist']
         and not a.fault and b.fault and a.goal==b.goal,'not the same pre-fault decision')
    p,q = [bank.pre_release[tree.node(r['case'],r['hist']),r['case'].goal] for r,w in rows]
    need(p['prefix']==q['prefix'],'different prefix at fault')
    eligible = tree.route(x['hist'])==a.goal and not p['held'] and q['target_mask']==3 and q['changed']==list(range(221,241))
    def event(r,w):
        c = r['case']
        result = None
        if w!='INVALID':
            leaf = bank.ends[tree.node(c,[*r['hist'],w])]
            phy = tree.evidence.physical(leaf,c.goal)
            need(phy['prefixes']['240']==r['prefix'],'wrong last action parent')
            result = phy['process']['terminal']['strict']
        return metrics.Return(c.key,c.fault,w,result)
    return metrics.Pair(event(x,u),event(y,v),eligible)


def grouped(rows):
    need(len(rows)%2==0,'odd request count')
    bank = m.old.bank()
    return [pair(bank,rows[i:i+2]) for i in range(0,len(rows),2)]


def panel(split,answers,*,archived=False):
    """External workers must answer all three variants. Only the pinned 8B reuses 275."""
    validate(split,answers,not archived)
    slots = {(mode,arm):[] for mode in MODES for arm in ARMS}
    for r,arm,k,t in visible(split,True):
        word = r['current'] if arm=='current' and archived else answers[k]
        slots[r['mode'],arm].append((r,word))
    table = {k:grouped(v) for k,v in slots.items()}
    per_mode = {}
    for mode in MODES:
        data = {a:table[mode,a] for a in ARMS}
        per_mode[mode] = dict(arms={a:metrics.summary(v) for a,v in data.items()},
            comparisons={a+'_to_'+b:metrics.difference(data[a],data[b]) for a,b in combinations(ARMS,2)},
            all_headings=metrics.shared(list(data.values())))
    result = dict(registered=len(policy.cases(split)),worker_inputs=len(answers),
                  reused_275=len(m.trials(split)) if archived else 0,columns=per_mode,
                  both_columns={a:metrics.shared([table[mode,a] for mode in MODES]) for a in ARMS},
                  all_six=metrics.shared(list(table.values())))
    if archived:
        old = grouped([(r,r['historical']) for r in m.trials(split) if r['mode']=='clear'])
        result['historical_only'] = dict(original=metrics.summary(old),
            original_to_current=metrics.difference(old,table['clear','current']))
        ref = m.parent.checked()['score'][split]['columns']
        for mode in MODES:
            c = per_mode[mode]['arms']['current']
            need(c['all']['strict']==ref[mode]['combined']['verified_strict_per_registered'] and
                 c['appropriate_both']==ref[mode]['appropriate_both'] and
                 c['strict_both']==ref[mode]['normal_and_blocked']['verified_per_registered'],'275 baseline mismatch')
    return result


def score(doc):
    need(set(doc)=={'contract',*SPLITS} and doc['contract']==m.locked(),'changed protocol')
    parsed = {}
    for s in SPLITS:
        rows = doc[s]
        need(type(rows) is list and all(type(x) is dict and set(x)=={'question','answer'} and
             type(x['question']) is str and type(x['answer']) is str for x in rows),'wrong transcript schema')
        parsed[s] = {x['question']:x['answer'] for x in rows}
        need(len(parsed[s])==len(rows),'duplicate answer')
        validate(s,parsed[s],True)
    return {s:panel(s,a) for s,a in parsed.items()}


def display(data):
    def fmt(v): return str(v['n'])+'/'+str(v['d'])
    for s in SPLITS:
        for mode in MODES:
            t = data[s]['columns'][mode]
            print('276 |',s,mode,'| current, past, returned | appropriate',
                  *(fmt(t['arms'][a]['appropriate_both']) for a in ARMS),
                  '| strict',*(fmt(t['arms'][a]['all']['strict']) for a in ARMS),
                  '| hand-back on fixed states, not new rollouts')


def run(archive,out,argv,timeout):
    need(argv and 0<timeout<=3600,'missing trusted worker or timeout')
    images = tree.read_images(m.old.bank(),archive)
    doc = dict(contract=m.locked())
    out.mkdir()
    seen = set()
    pending = out/'pending.json'
    with tree.worker(argv,timeout) as send:
        for s in SPLITS:
            doc[s] = []
            for r,arm,k,text in visible(s,True):
                need(k not in seen,'repeated request')
                seen.add(k)
                line = tree.payload(text,images[tree.pixel_id(r['rgb'])])
                tree.save(pending,dict(question=k))
                start = time.perf_counter_ns()
                raw = send(line)
                elapsed = time.perf_counter_ns()-start
                word = tree.parse_reply(raw,k).strip().upper()
                row = dict(question=k,answer=word if word in tree.wire.OPTIONS[2] else 'INVALID')
                tree.save(out/f'{len(seen):04d}.json',dict(row,wait_ns=elapsed))
                pending.unlink()
                doc[s].append(row)
    tree.save(out/'answers.json',doc)
    return score(doc)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    cmd = ap.add_subparsers(dest='action',required=True)
    start = cmd.add_parser('run')
    start.add_argument('archive',type=Path); start.add_argument('out',type=Path)
    start.add_argument('--timeout',type=float,default=300)
    start.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    audit = cmd.add_parser('score')
    audit.add_argument('input',type=Path); audit.add_argument('output',type=Path)
    args = ap.parse_args()
    if args.action=='run':
        result = run(args.archive,args.out,args.worker,args.timeout)
        tree.save(args.out/'card.json',result)
    else:
        need(args.input.stat().st_size<100000,'oversized transcript')
        result = score(json.loads(args.input.read_bytes(),object_pairs_hook=tree.strict_object))
        tree.save(args.output,result)
    display(result)
