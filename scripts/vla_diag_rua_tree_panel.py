"""Compare registered Tree-40 answer files offline, not model identities or deployment speeds.

Condition pairs share the user's request. Model decision pairs additionally require
identical text and both images. Forced tails change just the last physical choice.
"""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_tree as tree
from vla_diag_rua_tree import need, fraction, sha, encode
from vla_diag_rua_continuations import transitions

STAGES = ('pickup','placement','release','declaration')
SPLITS = dict(dev=slice(0,8),transfer=slice(8,40))


def selected(bank,submission):
    """Reroute the submission, rejecting missing, unreachable and duplicate choices."""
    checked = bank.score(submission)
    words = {x['question']:x['answer'] for x in submission['answers']}
    rows,answers = bank.play(lambda k,text,rgb:words[k])
    need(bank.report(rows,answers)==checked,'replay mismatch')
    return rows


def terminal(r):
    if r['physical'] is not None:
        return r['physical']['process']['terminal']['strict']


def tails(bank,r):
    """Hold selected pickup, placement, disturbance and initial physical history fixed."""
    h,c = r['history'],r['case']
    if len(h)<3:
        need(h[-1]=='INVALID' and r['physical'] is None and r['pre_release'] is None,'unaccounted early stop')
        return None
    options = {}
    for word in ('RETRACT','RETRY'):
        key = tree.node(c,[*h[:2],word])
        leaf = bank.ends[key]
        p = tree.evidence.physical(leaf,c.goal)
        need(bank.pre_release[key[:3],c.goal]==r['pre_release'] and
             p['prefixes']['220']==r['pre_release']['prefix'],'different history')
        options[word] = p
    a,b = options.values()
    need(a['prefixes']['240']==b['prefixes']['240'] and
         a['changed']==b['changed'] and a['held']==b['held'],'last action changed the prefix')
    need((h[2]=='INVALID' and r['physical'] is None) or
         (h[2] in options and r['physical']==options[h[2]]),'mismatched physical evidence')
    return tuple(p['process']['terminal']['strict'] for p in (a,b))


def stage(r,options):
    """First observed routing discrepancy; a separate detail from physical success."""
    h = r['history']; c = r['case']
    if h[0]=='INVALID': return 'invalid_pickup'
    if h[0]!=tree.wire.OPTIONS[0][c.item]: return 'wrong_pickup'
    if h[1]=='INVALID': return 'invalid_placement'
    if tree.route(h)!=c.goal: return 'wrong_placement'
    if h[2]=='INVALID': return 'invalid_recovery'
    if terminal(r): return 'strict_on_route'
    return 'missed_available_tail' if any(options) else 'neither_tail_succeeds'


def control(pairs):
    valid = [(r,opts) for r,opts in pairs if opts is not None]
    observed = [(r,opts) for r,opts in valid if terminal(r) is not None]
    n = len(valid)
    return dict(registered=len(pairs),routed_to_handback=n,not_reached=len(pairs)-n,
                outcomes_observed=len(observed),delegate_only=fraction(sum(a for _,(a,b) in valid),n),
                reopen_then_delegate=fraction(sum(b for _,(a,b) in valid),n),
                either_tail_upper_bound=fraction(sum(any(opts) for _,opts in valid),n),
                actual_per_opportunity=fraction(sum(terminal(r) for r,_ in observed),n),
                delegate_to_reopen=transitions(opts for _,opts in valid),
                selected_to_delegate=transitions((terminal(r),opts[0]) for r,opts in observed),
                selected_to_reopen=transitions((terminal(r),opts[1]) for r,opts in observed),
                selected_to_either=transitions((terminal(r),any(opts)) for r,opts in observed))


def jointly(groups):
    full = [group for group in groups if all(terminal(r) is not None for r in group)]
    passed = sum(all(terminal(r) for r in group) for group in full)
    return dict(complete=len(full),verified_per_scheduled=fraction(passed,len(groups)),
                given_complete=fraction(passed,len(full)))


def inputs(rows):
    by_stage = {s:{} for s in STAGES}
    for r in rows:
        for j,(k,w) in enumerate(zip(r['refs'],r['history'],strict=True)):
            need(by_stage[STAGES[j]].setdefault(k,w)==w,'conflicting answers for one stimulus')
    need(sum(map(len,by_stage.values()))==len(set().union(*by_stage.values())),'cross-stage reuse')
    return by_stage


def panel(bank,rows,split):
    need([r['case'] for r in rows]==tree.room.PLAN[SPLITS[split]],'wrong partition or order')
    core = tree.panel(rows)
    alternatives = [(r,tails(bank,r)) for r in rows]
    groups = [rows[i:i+4] for i in range(0,len(rows),4)]
    for g in groups:
        need(len({r['refs'][0] for r in g})==1 and
             [(r['case'].switch,r['case'].fault) for r in g]==[(False,False),(False,True),(True,False),(True,True)],
             'wrong matched family')
    refs = sum(len(r['refs']) for r in rows)
    distinct = {s:len(v) for s,v in inputs(rows).items()}
    return dict(selected=core,decision_references=refs,distinct_inputs=distinct,
                reuses_possible=refs-sum(distinct.values()),
                first_observed_discrepancy=dict(Counter(stage(r,opts) for r,opts in alternatives)),
                normal_and_blocked=jointly([rows[i:i+2] for i in range(0,len(rows),2)]),
                keep_and_change_normal=jointly([g[::2] for g in groups]),
                keep_and_change_blocked=jointly([g[1::2] for g in groups]),all_four=jointly(groups),
                same_upstream_tails=dict(normal=control(alternatives[::2]),blocked=control(alternatives[1::2]),
                                        combined=control(alternatives)))


def agreement(left,right):
    """Do not require the actions to agree to count an identical input."""
    a,b = inputs(left),inputs(right)
    same = {}
    for name in STAGES:
        keys = sorted(a[name].keys()&b[name].keys())
        pairs = [(a[name][k],b[name][k]) for k in keys]
        valid = [(x,y) for x,y in pairs if 'INVALID' not in (x,y)]
        same[name] = dict(distinct_identical_inputs=len(keys),left_only=len(a[name])-len(keys),
                          right_only=len(b[name])-len(keys),invalid_either=len(pairs)-len(valid),
                          agree_when_legal=fraction(sum(x==y for x,y in valid),len(valid)),
                          answers=dict(Counter(x+'->'+y for x,y in pairs)))
    pairs = list(zip(left,right,strict=True))
    need(all(x['case'].key==y['case'].key for x,y in pairs),'unrelated requests')
    def delta(pairs):
        common = [(terminal(x),terminal(y)) for x,y in pairs if None not in (terminal(x),terminal(y))]
        return dict(registered=len(pairs),both_observed=len(common),strict=transitions(common))
    return dict(matched_inputs=same,normal=delta(pairs[::2]),blocked=delta(pairs[1::2]),combined=delta(pairs))


def compare(bank,submissions):
    need(1<=len(submissions)<=16 and all(re.fullmatch('[A-Za-z0-9_-]{1,40}',k) for k in submissions),'bad labels')
    peers = {name:selected(bank,sub) for name,sub in submissions.items()}
    def split_card(split,bounds):
        parts = {name:rows[bounds] for name,rows in peers.items()}
        return dict(peers={name:panel(bank,rows,split) for name,rows in parts.items()},
                    comparisons=[dict(left=a,right=b,**agreement(parts[a],parts[b])) for a,b in combinations(parts,2)])
    return dict(schema='rua-tree40-panel-v1',roster=bank.pin,new_rollouts=0,pace=False,
                submitted={name:sha(encode(sub)) for name,sub in submissions.items()},
                **{split:split_card(split,s) for split,s in SPLITS.items()})


def display(card):
    def fmt(r): return str(r['n'])+'/'+str(r['d'])
    for s in SPLITS:
        for name,r in card[s]['peers'].items():
            core = r['selected']; tails = r['same_upstream_tails']['combined']
            print('Tree-40 |',s,name,'| strict',fmt(core['combined']['verified_strict_per_registered']),
                  '| both releases',fmt(r['normal_and_blocked']['verified_per_scheduled']),
                  '| appropriate both',fmt(core['appropriate_both']),
                  '| delegate, reopen, either given handback',*(fmt(tails[k]) for k in
                     ('delegate_only','reopen_then_delegate','either_tail_upper_bound')))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output',type=Path)
    ap.add_argument('--peer',nargs=2,metavar=('LABEL','ANSWERS'),action='append',required=True)
    args = ap.parse_args()
    subs = {}
    for name,path in args.peer:
        need(name not in subs,'duplicate peer label')
        subs[name] = tree.load_submission(Path(path))
    result = compare(tree.Tree(),subs)
    tree.save(args.output,result)
    display(result)
