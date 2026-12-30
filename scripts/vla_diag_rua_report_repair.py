"""Separate reported errors from the same physical opportunities to repair them. No policy calls."""
from collections import Counter

GOALS = ('ap-br','ar-bp')
SHARED = ('ap-bp','ar-br')
ACTIONS = ('continue','misplaced','review','neither','invalid')
METRICS = ('strict','witnessed')


def need(ok,message):
    if not ok:
        raise ValueError(message)


def records(grid,answers):
    need(grid and set(grid)==set(answers),'different hand-backs')
    keys = {(s,g,b) for s,_,_ in grid for g in GOALS for b in GOALS}
    need(keys==set(grid),'need both placements for both instructions')
    panel = {}
    for key,(state,_,report) in answers.items():
        need(report in ACTIONS and state in ('ready','wrong_bin','unconfirmed'),'unknown report or position')
        pair = grid[key]
        need(set(pair)=={'keep','reroute_b','regrasp_a','both'} and
             all(q['start'] in ('ready','wrong_bin','unconfirmed','ambiguous') and
                 ('unconfirmed' if q['start']=='ambiguous' else q['start'])==state and
                 all(type(q[m]) is bool for m in METRICS) and not (q['witnessed'] and not q['strict'])
                 for q in pair.values()),'changed starting label or physical outcome')
        panel[key] = (state,report,{m:(pair['keep'][m],pair['both'][m]) for m in METRICS})
    return panel


def compare(rows,metric):
    cells = Counter(dict.fromkeys(('both','only_keep','only_repair','neither'),0))
    earned = set()
    carry_through = reported_pass = gain = loss = any_wrong = reporting = 0
    loss_no_reply = loss_redirect = 0
    for key,(state,action,flags) in rows.items():
        before,other = flags[metric]
        cells[('both' if other else 'only_keep') if before else ('only_repair' if other else 'neither')] += 1
        triggered = action=='misplaced'
        ok = (action=='continue' and before) or (triggered and other)
        if ok:
            earned.add(key)
        carry_through += action=='continue' and before
        reported_pass += triggered and other
        gain += ok and not before
        loss += before and not ok
        loss_no_reply += before and action not in ('continue','misplaced')
        loss_redirect += before and triggered and not other
        any_wrong += state=='wrong_bin' and not before and other
        reporting += state=='wrong_bin' and triggered and not before and other
    static = cells['both']+cells['only_keep']
    need(len(earned)==static+gain-loss==carry_through+reported_pass and loss==loss_no_reply+loss_redirect,
         'unbalanced comparison')
    return dict(opportunities=dict(cells),always_keep=static,report_stop=carry_through,
                host_credit=len(earned),reported_pass=reported_pass,paired_gain=gain,paired_loss=loss,
                lost_to_abstain_or_invalid=loss_no_reply,lost_to_reversal=loss_redirect,
                wrong_repair_only=any_wrong,wrong_repair_only_reported=reporting,
                capture_fraction=[reporting,any_wrong] if any_wrong else None),earned


def population(entries):
    wrong = {k:v for k,v in entries.items() if v[0]=='wrong_bin'}
    by = {}
    # The requested bin for A determines the actual other bin only on a stable wrong placement.
    for box,g in [('basket','ap-br'),('tray','ar-bp'),('all',None)]:
        group = {k:v for k,v in wrong.items() if g is None or k[1]==g}
        hit = {k:v for k,v in group.items() if v[1]=='misplaced'}
        def count(metric,which):
            return sum(not d[metric][0] and d[metric][1] for _,_,d in which.values())
        by[box] = dict(n=len(group),reported=len(hit),continued=sum(r[1]=='continue' for r in group.values()),
                       **{m:dict(only_repair=count(m,group),reported_only_repair=count(m,hit),
                                 reported_pass=sum(d[m][1] for _,_,d in hit.values())) for m in METRICS})
    out = dict(observed=len(entries),wrong=by,actions={a:sum(v[1]==a for v in entries.values()) for a in ACTIONS},
               unconfirmed=sum(v[0]=='unconfirmed' for v in entries.values()),
               false_trigger=sum(v[0]=='ready' and v[1]=='misplaced' for v in entries.values()))
    accepted = {}
    for m in METRICS:
        out[m],accepted[m] = compare(entries,m)
    need(accepted['witnessed']<=accepted['strict'],'witness without strict')
    out['unverified_strict_credit'] = len(accepted['strict']-accepted['witnessed'])
    return out,accepted


def grade(panel,choices):
    intended = {(s,g) for s,g,_ in panel}
    need(set(choices)==intended and all(b in (*GOALS,*SHARED,'INVALID') for b in choices.values()),
         'unobserved initial response')
    subset = {(*k,b):panel[(*k,b)] for k,b in choices.items() if b in GOALS}
    forced,success = population(panel)
    selected,_ = population(subset)
    forced.update(n=len(panel),instructions=len(intended),both_prefixes={
        m:sum(all((*k,b) in passed for b in GOALS) for k in intended) for m,passed in success.items()})
    selected.update(n=len(choices),unobserved_shared=sum(b in SHARED for b in choices.values()),
                    no_dispatch=sum(b=='INVALID' for b in choices.values()))
    need(selected['n']==selected['observed']+selected['no_dispatch']+selected['unobserved_shared'],
         'selection changed denominator')
    return dict(forced=forced,selected=selected)
