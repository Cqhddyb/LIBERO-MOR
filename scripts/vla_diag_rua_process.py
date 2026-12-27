"""Join routing, recovery, reporting and changed goals. No scalar rank or new physical outcomes."""
import argparse
from collections import Counter
from itertools import product
from pathlib import Path

import vla_diag_rua_intent_format as menus
import vla_diag_rua_joint as joint
from vla_diag_rua_joint import encode, need, sha, tree
from vla_diag_rua_intent_format import p

SINGLE=menus.single_menu()
PANELS={'mixed':menus.exam.mixed,'single':SINGLE}
VERSION='rua-process-v1'
FORK_TYPES=('both','same_direct','same_delegate','reversed','invalid')
STAGES=('invalid','wrong_package','wrong_destination','matched')


def routing(normal,blocked):
    """A missing early answer creates no observed opportunity. Never splice an incorrect prefix."""
    a,b=normal['case'],blocked['case']
    history=blocked['history'][:2]
    need(not a.fault and b.fault and (a.init,a.goal)==(b.init,b.goal) and
         normal['refs'][:2]==blocked['refs'][:2] and history==normal['history'][:2],
         'not a normal/interrupted pair')
    if 'INVALID' in history:
        return 'invalid'
    pick,destination=p.f.tools(b.goal)
    if history[0]!=pick:
        return 'wrong_package'
    if history[1]!=destination:
        return 'wrong_destination'
    return 'matched'


def bind(bank,group,normal,blocked,stage):
    """Bind even an unreached supplied fork to the correct requested goal, never to a row offset."""
    case=blocked['case']
    label=p.b.label(group)
    need((label['layout'],label['route'])==(case.init,case.goal),'wrong layout or goal')
    words=p.f.tools(case.goal)
    key,text,rgb=bank.question(case,words)
    view=bank.nodes[tree.node(case,words)]
    need(sha(encode(view))==label['observation'],'opening or view drift')
    for i in p.b.indices(group):
        job,leaf=p.b.source(i)
        endpoint=bank.ends[tree.node(case,words+[job['suffix']])]
        need(job['tools']==words and endpoint['physical']==leaf['physical'] and endpoint['views'][2]==view,
             'incorrect command or state prefix')
    for session in PANELS.values():
        spec,texts=session.panel.frozen()
        row=spec['rows'][group]
        need(row['key']==label['key'] and row['layout']==case.init,'foreign menu state')
        for intent in p.INTENTS:
            for first in p.ACTIONS:
                for mode in p.MODES:
                    k=row['refs'][intent][first][mode]
                    need(spec['inputs'][k]['rgb']==rgb and texts[k].rsplit('\n',5)[0]==text.rsplit('\n',1)[0],
                         'changed pre-instruction history or camera')
    if stage!='matched':
        return None
    a,b=normal['pre_release'],blocked['pre_release']
    need(normal['refs'][2]==bank.question(normal['case'],words)[0] and blocked['refs'][2]==key and
         a['prefix']==b['prefix'] and not a['held'] and not a['changed'] and b['target_mask']==3 and
         b['changed']==list(range(221,241)),'unverified recovery opportunity')
    return (normal['history'][2],blocked['history'][2])==('RETRACT','RETRY')


def classify(row,mode,first,answers):
    actions=[p.choice(first,mode,answers[row['refs'][intent][first][mode]]) for intent in p.INTENTS]
    if None in actions:
        return 'invalid'
    if actions[0]==actions[1]:
        return 'same_'+actions[0]
    return 'both' if all(row['table'][a][i] for a,i in zip(actions,p.INTENTS,strict=True)) else 'reversed'


def profile(records,session,mode,answers):
    rows=session.panel.frozen()[0]['rows']
    matched=[r for r in records if r['route']=='matched']
    def summarize(part):
        labels={}
        for first in p.ACTIONS:
            labels[first]=[classify(rows[r['group']],mode,first,answers) for r in part]
        def stats(values):
            counts=Counter(values)
            return dict(types={k:counts[k] for k in FORK_TYPES},
                        both_intents=tree.fraction(counts['both'],len(part)))
        all_four=[a=='both' and b=='both' for a,b in zip(*labels.values(),strict=True)]
        return dict(by_first={k:stats(v) for k,v in labels.items()},
                    both_orders=tree.fraction(sum(all_four),len(part)))
    supplied=summarize(records)
    reached=summarize(matched)
    selective=summarize([r for r in matched if r['appropriate']])
    return dict(supplied=supplied,route_matched=reached,also_appropriate=selective,
                route_and_all_four=tree.fraction(reached['both_orders']['n'],len(records)),
                route_appropriate_and_all_four=tree.fraction(selective['both_orders']['n'],len(records)))


def score(original,mixed,single):
    prior=joint.score(original)
    changed=menus.compare(mixed,single)
    docs={'mixed':mixed,'single':single}
    keys=[set(d['answers']) for d in (original,mixed,single)]
    count=sum(map(len,keys))
    need(len(set.union(*keys))==count,'overlapping input; do not double-charge')
    bank=p.e.bank()
    rows,used=bank.play(lambda k,text,rgb:original['answers'][k])
    need(bank.report(rows,used)==prior['routed'],'different original routes')
    # The last two assignments within each layout have opposite ordering in the two banks.
    groups={(p.b.label(g)['layout'],p.b.label(g)['route']):g for g in range(20)}
    pairs=[]
    for normal,blocked in zip(rows[::2],rows[1::2],strict=True):
        c=blocked['case']
        g=groups.pop((c.init,c.goal))
        stage=routing(normal,blocked)
        appropriate=bind(bank,g,normal,blocked,stage)
        pairs.append(dict(group=g,normal=normal['case'].key,blocked=c.key,route=stage,appropriate=appropriate))
    need(not groups,'incomplete pairing')
    result=dict(version=VERSION,unique_packets=count,new_physical_trials=0,pace=False,
                sources={k:sha(encode(v)) for k,v in dict(joint=original,**docs).items()},
                original=prior,menus=changed,pairs=pairs)
    for split,part in [('dev',pairs[:4]),('transfer',pairs[4:])]:
        before=prior['routed'][split]
        stages=Counter(r['route'] for r in part)
        n=stages['matched']
        ok=sum(r['appropriate'] is True for r in part)
        need(before['eligible_pairs']==tree.fraction(n,len(part)) and before['appropriate_both']==tree.fraction(ok,n)
             and before['correct_route']==tree.fraction(n*2,len(part)*2),'early-stage disagreement')
        views={}
        for name,session in PANELS.items():
            views[name]={}
            for mode in p.MODES:
                report=profile(part,session,mode,docs[name]['answers'])
                need(report['supplied']['both_orders']==changed[name][split][mode]['all_four'],
                     'supplied menu disagreement')
                views[name][mode]=report
        result[split]=dict(registered_pairs=len(part),route={k:stages[k] for k in STAGES},
                           appropriate=tree.fraction(ok,n),interfaces=views)
    return result


def display(doc):
    t=doc['transfer']
    terminal=doc['original']['routed']['transfer']['combined']['declaration']
    print('Original | pairs',t['registered_pairs'],'| route',t['route'],'| appropriate on both',tree.fmt(t['appropriate']))
    print('Original declarations only | false DONE / DONE',tree.fmt(terminal['false_done_among_done']),
          '| DONE / strict',tree.fmt(terminal['done_if_positive']))
    for name,items in t['interfaces'].items():
        for mode,r in items.items():
            print(name,mode,'| both goals when direct first / second, then in both orders:')
            for part in ('supplied','route_matched','also_appropriate'):
                v=r[part]
                print(' ',part,*[tree.fmt(v['by_first'][k]['both_intents']) for k in p.ACTIONS],tree.fmt(v['both_orders']))
    print('Cross-panel diagnostics only. No new rollouts or final declarations for changed goals.')


def read(paths):
    return score(*(tree.load_submission(f) for f in paths))


def verify(archive,paths):
    a,b,c=paths
    original=joint.verify(a,archive)
    dual=menus.verify(archive,b)
    single=menus.verify(archive,c,SINGLE)
    report=read([f/'answers.json' for f in paths])
    need((report['original'],report['menus']['mixed'],report['menus']['single'])==(original,dual,single),
         'component scores changed')
    return report


def preflight():
    # Enumerate even the original branches an external worker will not reach.
    original=set(joint.x.checked()[0]['inputs'])
    bank=p.e.bank()
    for case in p.room.PLAN:
        for depth in range(4):
            for history in product(*joint.wire.OPTIONS[:depth]):
                original.add(bank.question(case,list(history))[0])
    mixed,single=(set(m.keys('all')) for m in PANELS.values())
    need(not mixed&single and not (mixed|single)&original,'overlapping visible packet')
    return len(original),len(mixed),len(single)


def run(archive,out,argv,timeout):
    """Same argv in three fresh processes. Each protocol retains its own exclusive receipts."""
    need(argv and 0<timeout<=3600 and not out.exists(),'use a fresh directory and trusted worker')
    preflight()
    out.mkdir(parents=True)
    paths=[out/k for k in ('joint','mixed','single')]
    joint.run(archive,paths[0],argv,timeout)
    for path,menu in zip(paths[1:],PANELS.values(),strict=True):
        menus.run(archive,path,argv,timeout,menu)
    report=verify(archive,paths)
    tree.save(out/'process.json',report)
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='op',required=True)
    sub.add_parser('self-check')
    for op in ('run','score','verify'):
        q=sub.add_parser(op)
        if op!='score':
            q.add_argument('archive',type=Path)
        if op!='run':
            q.add_argument('inputs',nargs=3,type=Path,metavar='INPUT',help='joint, mixed, single in that order')
        q.add_argument('out',type=Path)
        if op=='run':
            q.add_argument('--timeout',type=float,default=300)
            q.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a=ap.parse_args()
    if a.op=='self-check':
        report=score(joint.panel(lambda *_:'INVALID')[0],menus.control('first'),menus.control('first',SINGLE))
    elif a.op=='run':
        report=run(a.archive,a.out,a.worker,a.timeout)
    else:
        report=read(a.inputs) if a.op=='score' else verify(a.archive,a.inputs)
        tree.save(a.out,report)
    display(report)


if __name__=='__main__':
    main()
