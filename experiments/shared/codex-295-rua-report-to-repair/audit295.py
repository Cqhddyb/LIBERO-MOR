"""Offline fixed host rules evaluated on previously measured branches. Not a live retry."""
import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-291-rua-delegation-chain'),
                str(HERE.parent/'codex-293-rua-split-repair')]
import audit293 as physical
import recount291 as decisions
from audit291 import exam,e,api,frames,pin,require,read,dump,tools
from recount295 import check
import vla_diag_rua_report_repair as score


@lru_cache(None)
def controls():
    from seal293 import REST,CARD
    summary = physical.full(REST)
    require(pin(summary)==CARD==pin(physical.load(physical.HERE/'card.json',CARD)),'different controls')
    result = {}
    for key,phase,seal in [('dev','pilot',physical.PILOT),('transfer','rest',REST)]:
        rows = physical.checked(phase,seal)
        items = frames.panel(key)[1]
        for (ref,view,_),r in zip(items,rows[::4],strict=True):
            t = r['ticket']
            require(all(ref[k]==t[k] for k in ('slot','scene')) and t['branch']==ref['goal'] and
                    t['capture']==view['views'][1]['capture'] and t['handback']==view['views'][1]['before'] and
                    t['source']==view['ticket']['source'],'different hand-back or source action')
        result[key] = items,rows,physical.card.grid(rows)
    return CARD,result


def dispatch(items,menu,initial):
    raw = {c['question']:c['letter'] for c in initial['calls']}
    lookup = {api.v.swap.route(g,-1):g for g in (*score.GOALS,*score.SHARED)}
    choices = {}
    for r,_,_ in items:
        require(r['order']==[1,-1],'wrong layout')
        key = api.v.question(api.v.text(r['instruction'],menu),r['rgb'][1])
        tool = api.v.decode(raw[key],menu)
        choices[r['slot'],r['goal']] = 'INVALID' if tool=='INVALID' else lookup[tool]
    return choices


def run():
    proofs,inputs = controls()
    chain = decisions.verify()
    require(pin(chain)=='7e691204592b2dcaff8a2eb48ba87965625456138e1d6c1fe7e8f91d557114bd','different chain')
    doc = dict(physical=proofs,chain=pin(chain),new_calls=0,new_episodes=0,host='report-then-reverse-both-v1')
    for name,(items,raw,grid) in inputs.items():
        doc[name] = {}
        _,logs,answers = exam.matched(name)
        for peer in exam.PEERS:
            folder = e.HERE if peer=='8B' else e.prior.HERE
            initial = read(folder/(name+'.json.gz'))
            mapped = tools.score.table(items,answers[peer])
            doc[name][peer] = {}
            for menu in api.MENUS:
                choices = dispatch(items,menu,initial)
                doc[name][peer][menu] = {}
                for condition in api.CONDITIONS:
                    panel = score.records(grid,mapped[menu,condition])
                    result = score.grade(panel,choices)
                    check(items,menu,condition,api,initial,logs[peer],raw,result)
                    old = chain[name][peer][condition][menu]['selected_branch']
                    selected = result['selected']
                    reversed_errors = [panel[s,g,b][1] for (s,g),b in choices.items()
                                       if b in score.GOALS and b!=g and panel[s,g,b][0]=='wrong_bin']
                    require(all(selected[k]==old[k] for k in ('unobserved_shared','no_dispatch')) and
                            selected['observed']==old['split'] and
                            reversed_errors.count('misplaced')==old['other_split_reported'] and
                            len(reversed_errors)==old['other_split_wrong_bin'],'different initial selections')
                    doc[name][peer][menu][condition] = result
    return doc


def external(phase,profile,file,seal):
    """Use a new participant's sealed 290 answer log on the archived feedback inputs, forced arms only."""
    proofs,inputs = controls()
    items,_,grid = inputs[phase]
    spec = exam.plan(phase)
    log = tools.parse(file)
    tools.grade(spec,items,profile,log,seal)
    answers = tools.adapter.check_receipt(spec,profile,log)
    mapped = tools.score.table(items,answers)
    out = dict(physical=proofs,panel=phase,profile=profile,answers=seal,checkpoint_authenticated=False,
               initial_selection_available=False,forced={})
    for menu in api.MENUS:
        out['forced'][menu] = {}
        for condition in api.CONDITIONS:
            panel = score.records(grid,mapped[menu,condition])
            unused = {(s,g):'INVALID' for s,g,_ in panel}
            out['forced'][menu][condition] = score.grade(panel,unused)['forced']
    return out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_subparsers(dest='action',required=True)
    v = cmd.add_parser('verify')
    v.add_argument('--json',action='store_true')
    q = cmd.add_parser('grade')
    q.add_argument('phase',choices=('dev','transfer'))
    q.add_argument('profile')
    q.add_argument('file',type=Path)
    q.add_argument('seal')
    args = p.parse_args()
    if args.action=='grade':
        print(dump(external(args.phase,args.profile,args.file,args.seal)).decode())
    else:
        result = run()
        require(pin(result)==pin(read(HERE/'card.json')),'wrong report credit')
        if args.json:
            print(dump(result).decode())
        else:
            print('Fresh transfer | wrong | reported | only repair can pass: reported / available (strict; witness)')
            for peer,menus in result['transfer'].items():
                for menu,records in menus.items():
                    for name,v in records['fresh'].items():
                        w = v['wrong']['all']
                        print(peer,menu,name,w['n'],w['reported'],*[v[k]['capture_fraction'] for k in score.METRICS])
            print('Recorded actions, fixed host response. Not an agent-selected or live recovery.')
