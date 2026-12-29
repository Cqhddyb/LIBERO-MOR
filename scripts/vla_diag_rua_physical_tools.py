"""Score a sealed upper-level choice against ALL measured low-level actions from the same reset.

The tool's own task result is not a substitute for the user's goal. Receipts may
be reused across routers and menus; references are not new physical rollouts.
"""
from collections import Counter
import re

if __package__:
    from . import vla_diag_rua_visual_tool as visual
else:
    import vla_diag_rua_visual_tool as visual

need = visual.need
swap = visual.swap
GOALS = swap.square.GOALS
ATOMS = ('ap','ar','bp','br')
BINS = ('wooden_tray_1','basket_1')


def commands(goal,side):
    """Return the menu-independent physical branch corresponding to a user goal."""
    return swap.route(goal,side)


def rescore(scene,goal,streams):
    """Recompute under a *requested* goal, even if the executed branch was different."""
    need(scene in swap.SCENES and goal in GOALS,'unknown user intention')
    ids = [k+'_1' for k in swap.SCENES[scene].objects]
    atoms,fingers = streams['atoms'],streams['fingers']
    need(set(atoms)==set(ATOMS) and set(fingers)==set(ids) and
         all(type(s) is str and re.fullmatch('[0-3]{560}',s) for s in [*fingers.values(),*atoms.values()]),
         'incomplete atom or contact stream')
    desired = goal.split('-')
    others = {ids[-1]} | (set(BINS)-{BINS[int(k[1]=='r')] for k in desired})
    need(others<=set(fingers),'missing bystander')
    clean = []
    contiguous = 0
    side = False
    for i,(x,y) in enumerate(zip(*(atoms[k] for k in desired),strict=True)):
        clean.append(x in '13' and y in '13' and all(seq[i]=='0' for seq in fingers.values()))
        contiguous = contiguous+1 if any(fingers[k][i]!='0' for k in others) else 0
        side |= contiguous>=3
    bits = ''.join('1' if t else '0' for t in clean)
    hit = bits.find('1'*10)
    first = hit+10 if hit>=0 else None
    strict = bits.endswith('1'*10)
    followed = first is not None and first<=540
    return dict(strict=strict,first_strict=first,followed=followed,
                strict20=all(clean[first:first+20]) if followed else None,
                lost=not strict if first is not None else None,other_run3=side,
                supported=all(atoms[k].endswith('3'*10) for k in desired),
                reversed_predicate=any(set(atoms[k][-10:]) & set('13') for k in set(ATOMS)-set(desired)))


def matrix(refs,bank):
    """bank is keyed by (original slot, layout 0/1, left/right tool), never by the answer."""
    visual.design(refs)
    table = {}
    seen = set()
    for r in refs:
        need(r['order']==[1,-1],'unsupported layout order')
        for layout,side in enumerate(r['order']):
            tool = commands(r['goal'],side)
            key = (r['slot'],layout,tool)
            need(key in bank and key not in seen,'missing or duplicate tool')
            seen.add(key)
            record = bank[key]
            need(record['camera']==r['keys'][layout] and record['goal']==r['goal'] and record['scene']==r['scene'],
                 'wrong tool, visual receipt or reset')
            for user in GOALS:
                flags = rescore(r['scene'],user,record['streams'])
                if user==r['goal']:
                    need(all(record['own'][k]==v for k,v in flags.items()),'own-goal judge mismatch')
                table.setdefault((r['slot'],user,layout),{})[tool] = flags
    need(seen==set(bank) and len(table)==len(bank) and all(set(t)==set(swap.TOOLS) for t in table.values()),
         'unpaired physical branches')
    return table


def attribution(options,correct,choice):
    need(set(options)==set(swap.TOOLS) and correct in options and choice in (*swap.TOOLS,'INVALID'),
         'unregistered tool')
    good = options[correct]['strict']
    any_solution = any(row['strict'] for row in options.values())
    hit = options.get(choice)
    passed = hit is not None and hit['strict']
    if hit is None:
        case = 'invalid'
    elif choice==correct:
        case = 'correct_success' if passed else 'correct_failure'
    else:
        case = 'wrong_success' if passed else 'wrong_failure'
    return dict(case=case,strict=passed,correct_tool_strict=good,any_tool_strict=any_solution,
                switch_rescue=not passed and good,loss_if_correct=passed and not good,
                other_only=not passed and not good and any_solution,chosen=hit)


def aggregate(results):
    c = Counter(n=0,strict=0,correct_success=0,correct_failure=0,wrong_success=0,wrong_failure=0,invalid=0,
                correct_tool_strict=0,any_tool_strict=0,switch_rescue=0,loss_if_correct=0,other_only=0,
                invalid_rescue=0,executed=0,first_strict=0,lost=0,followed=0,strict20=0,other_run3=0)
    for r in results:
        c['n'] += 1
        c[r['case']] += 1
        for k in ('strict','correct_tool_strict','any_tool_strict','switch_rescue','loss_if_correct','other_only'):
            c[k] += int(r[k])
        chosen = r['chosen']
        if chosen is None:
            c['invalid_rescue'] += int(r['switch_rescue'])
            continue
        c['executed'] += 1
        c['first_strict'] += int(chosen['first_strict'] is not None)
        for k in ('lost','followed','strict20','other_run3'):
            c[k] += int(chosen[k] is True)
    need(c['n']==c['executed']+c['invalid']==sum(c[k] for k in
         ('invalid','correct_success','correct_failure','wrong_success','wrong_failure')) and
         c['strict']==c['correct_success']+c['wrong_success']==c['first_strict']-c['lost'] and
         c['strict']+c['switch_rescue']-c['loss_if_correct']==c['correct_tool_strict'] and
         c['strict']+c['switch_rescue']+c['other_only']==c['any_tool_strict'] and
         c['strict20']<=c['followed']<=c['first_strict']<=c['executed'],'inconsistent physical attribution')
    return dict(c)


def score(refs,answers,table):
    prompts,lookup = visual.design(refs)
    need(set(answers)==set(prompts) and set(table)=={(r['slot'],r['goal'],i) for r in refs for i in (0,1)},
         'complete answers and both physical layouts required')
    cards = {}
    for menu in visual.ALIASES:
        cards[menu] = {}
        for view in ('real','gray'):
            records = []
            pair = {k:Counter(n=0,both_strict=0,both_selected=0,both_selected_strict=0,both_correct_tool=0,
                              both_any_tool=0,original_strict=0,exchanged_strict=0) for k in ('split','shared')}
            all_eight = 0
            for offset in range(0,len(refs),4):
                complete = True
                for r in refs[offset:offset+4]:
                    slot,g = r['slot'],r['goal']
                    kind = 'split' if g in swap.square.SPLIT else 'shared'
                    outcomes,selected = [],[]
                    for i,side in enumerate(r['order']):
                        key = lookup[slot,g,menu,view,i]
                        choice = visual.decode(answers[key],menu)
                        correct = commands(g,side)
                        d = attribution(table[slot,g,i],correct,choice)
                        records.append((i,kind,d))
                        selected.append(correct==choice)
                        outcomes.append(d)
                    left,right = outcomes
                    passed = left['strict'] and right['strict']
                    complete &= passed
                    pair[kind].update(n=1,both_strict=int(passed),both_selected=int(all(selected)),
                                      both_selected_strict=int(all(selected) and passed),
                                      both_correct_tool=int(all(d['correct_tool_strict'] for d in outcomes)),
                                      both_any_tool=int(all(d['any_tool_strict'] for d in outcomes)),
                                      original_strict=int(left['strict']),exchanged_strict=int(right['strict']))
                all_eight += int(complete)
            cards[menu][view] = dict(total=aggregate(d for _,_,d in records),all_eight=all_eight,
                 pairs={k:dict(v) for k,v in pair.items()},
                 breakdown={name:{k:aggregate(d for layout,t,d in records if layout==i and k==t) for k in pair}
                            for i,name in enumerate(('original','exchanged'))})
    return dict(schema='paired-physical-choices-v1',starts=len(refs)//4,model_queries=len(prompts),
                references=len(lookup),distinct_physical_branches=len(refs)*2,online_episodes=0,menus=cards)
