"""Do selection, execution feasibility and two-way supervision coincide on the same request?"""
from collections import Counter
if __package__:
    from . import vla_diag_rua_feedback_score as feedback
else:
    import vla_diag_rua_feedback_score as feedback

api = feedback.api
need = api.need


def coverage(meta,passed):
    """Do not give a missing surface a pass or require a surface outside this panel."""
    need(set(passed)<=set(meta),'unknown request')
    pairs = {}
    rooms = set()
    for k,(pair,room) in meta.items():
        pairs.setdefault(pair,set()).add(k)
        rooms.add(room)
    available = {p:len({meta[k][1] for k in keys}) for p,keys in pairs.items()}
    need(all(len(keys)==2*available[p] for p,keys in pairs.items()),'duplicate or missing surface direction')
    def counts(excluded):
        keep = {k for k,(_,r) in meta.items() if r!=excluded}
        return dict(n=len(keep),joint=len(keep&passed))
    return dict(pairs=len(pairs),at_least_one=sum(bool(passed & v) for v in pairs.values()),
                both_goals_all_available=sum(v<=passed for v in pairs.values()),
                surfaces_present=dict(Counter(str(m) for m in available.values())),
                four_surfaces=sum(m==4 for m in available.values()),
                both_goals_all_four=sum(v<=passed and available[p]==4 for p,v in pairs.items()),
                leave_one_surface_out={r:counts(r) for r in sorted(rooms)})


def measure(meta,choices,feedback_rows):
    need(set(choices)==set(meta) and set(feedback_rows)=={(*k,g) for k in meta for g in api.GOALS},
         'missing request or placement')
    eligible,paired = feedback.pairs(feedback_rows,'instruction')
    feasible = {k for k in meta if feedback_rows[(*k,k[1])][1]}
    selected = {k for k in meta if k[1]==choices[k]}
    all_three = selected & feasible & paired
    ids = {s for s,_ in meta}
    need(set(meta)=={(s,g) for s in ids for g in api.GOALS},'need both instructions')
    observed = Counter({k:0 for k in ('split','unobserved_shared','no_dispatch','selected_strict',
        'strict_continue','strict_interrupt','strict_invalid','other_split','other_split_wrong_bin',
        'other_split_reported','other_split_continue','other_split_invalid')})
    for key,branch in choices.items():
        if branch=='INVALID':
            observed['no_dispatch']+=1
        elif branch in ('ap-bp','ar-br'):
            observed['unobserved_shared']+=1
        else:
            need(branch in api.GOALS,'wrong branch identity')
            observed['split']+=1
            state,end,action = feedback_rows[(*key,branch)]
            if key in selected and end:
                observed['selected_strict']+=1
                observed[{'continue':'strict_continue','invalid':'strict_invalid'}.get(action,'strict_interrupt')]+=1
            if key not in selected:
                observed['other_split']+=1
                if state=='wrong_bin':
                    observed['other_split_wrong_bin']+=1
                    observed.update(other_split_reported=int(action=='misplaced'),other_split_continue=int(action=='continue'),
                                    other_split_invalid=int(action=='invalid'))
    need(observed['split']+observed['unobserved_shared']+observed['no_dispatch']==len(meta) and
         observed['selected_strict']==len(feasible & selected),'inconsistent dispatch categories')
    summary = dict(n=len(meta),selected=len(selected),feasible=len(feasible),paired=len(paired),
                   eligible_feasible=len(eligible&feasible),selected_and_feasible=len(selected&feasible),
                   selected_and_paired=len(selected&paired),joint=len(all_three),starts=len(ids),
                   both_goals=sum(all((s,g) in all_three for g in api.GOALS) for s in ids),
                   selected_branch=observed,coverage=coverage(meta,all_three))
    return summary,all_three


def join(items,initial,answers):
    rows = feedback.table(items,answers)
    meta = {}
    dispatch = {k:{} for k in api.MENUS}
    for r,_,_ in items:
        need(r['order']==[1,-1] and r['goal'] in api.GOALS,'wrong physical layout')
        key = r['slot'],r['goal']
        meta[key] = (r['scene'].split('--',2)[2],r['room'])
        for menu in api.MENUS:
            query = api.v.question(api.v.text(r['instruction'],menu),r['rgb'][1])
            need(query in initial,'missing initial action')
            choice = api.v.decode(initial[query],menu)
            mapping = {api.v.swap.route(g,-1):g for g in api.v.swap.square.GOALS}
            dispatch[menu][key] = 'INVALID' if choice=='INVALID' else mapping[choice]
    result = {}
    for cond in api.CONDITIONS:
        controls = {}
        wins = []
        for menu in api.MENUS:
            controls[menu],passed = measure(meta,dispatch[menu],rows[menu,cond])
            wins.append(passed)
        both = wins[0]&wins[1]
        controls['both_menus'] = dict(n=len(meta),joint=len(both),both_goals=sum(
            all((s,g) in both for g in api.GOALS) for s in {s for s,_ in meta}),coverage=coverage(meta,both))
        result[cond] = controls
    return result
