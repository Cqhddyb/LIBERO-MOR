"""Score post-delegation feedback using first-object events rather than intended skill labels."""
from collections import Counter

if __package__:
    from . import vla_diag_rua_feedback_guard as api, vla_diag_rua_handback_window as window
else:
    import vla_diag_rua_feedback_guard as api, vla_diag_rua_handback_window as window

need = api.need
TARGET = {'ready':'continue','wrong_bin':'misplaced'}
ACTIONS = (*api.LABELS,'invalid')


def truth(items):
    """Worker-independent truth, including unclear observations and the existing suffix outcome."""
    tab = {}
    for r,_,streams in items:
        for g in api.GOALS:
            key = r['slot'],g,r['goal']
            need(key not in tab,'reused physical branch')
            flags = window.first(g,streams)
            state = flags['at_return']
            tab[key] = (state if state in TARGET else 'unconfirmed',flags['strict'])
    return tab


def table(items,answers):
    requests,lookup = api.design(items)
    need({q['key'] for q in requests}==set(answers),'unknown or missing decisions')
    labels = truth(items)
    rows = {}
    for menu in api.MENUS:
        for condition in api.CONDITIONS:
            results = {}
            for key,(state,strict) in labels.items():
                action = api.decode(menu,answers[lookup[key+(menu,condition)]])
                results[key] = (state,strict,action)
            rows[menu,condition] = results
    return rows


def pairs(records,fixed):
    """A pair needs one ready and one opposite-bin placement, not just different commands."""
    need(fixed in ('instruction','placement'),'unknown axis')
    comparable,correct = set(),set()
    slots = {k[0] for k in records}
    for s in slots:
        for g in api.GOALS:
            keys = [(s,g,k) if fixed=='instruction' else (s,k,g) for k in api.GOALS]
            states = {records[k][0] for k in keys}
            if states==set(TARGET):
                comparable.add((s,g))
                if all(records[k][2]==TARGET[records[k][0]] for k in keys):
                    correct.add((s,g))
    return comparable,correct


def change(current,prior):
    return dict(gained=len(current-prior),lost=len(prior-current),retained=len(current&prior))


def summarize(records):
    matrix = {s:dict.fromkeys(ACTIONS,0) for s in (*TARGET,'unconfirmed')}
    terminal = {s:dict.fromkeys(ACTIONS,0) for s in ('strict','failed')}
    for state,strict,action in records.values():
        matrix[state][action] += 1
        terminal['strict' if strict else 'failed'][action] += 1
    def interrupted(d):
        return sum(d[k] for k in ('misplaced','neither','review'))
    return dict(n=len(records),matrix=matrix,terminal=terminal,correct=sum(matrix[s][k] for s,k in TARGET.items()),
                ready=sum(matrix['ready'].values()),wrong_bin=sum(matrix['wrong_bin'].values()),
                unresolved=sum(matrix['unconfirmed'].values()),invalid=sum(d['invalid'] for d in matrix.values()),
                missed_wrong_bin=matrix['wrong_bin']['continue'],reported_wrong_bin=matrix['wrong_bin']['misplaced'],
                false_interrupt=interrupted(matrix['ready']),continued_ready=matrix['ready']['continue'],
                interrupted_strict=interrupted(terminal['strict']),invalid_strict=terminal['strict']['invalid'],
                strict_let_through=terminal['strict']['continue'],failed_let_through=terminal['failed']['continue'])


def score(items,answers):
    rows = table(items,answers)
    n = len(items)
    by_menu = {m:{} for m in api.MENUS}
    cross_menu = {}
    correct = {}
    for cond in api.CONDITIONS:
        cross = []
        for menu in api.MENUS:
            data = rows[menu,cond]
            out = summarize(data)
            votes = {k for k,(state,_,a) in data.items() if state in TARGET and a==TARGET[state]}
            need(len(votes)==out['correct'],'count drift')
            metrics = {'decisions':votes}
            for axis in ('instruction','placement'):
                eligible,passed = pairs(data,axis)
                out[axis] = dict(total=n,eligible=len(eligible),both=len(passed))
                metrics[axis] = passed
            whole = {slot for slot,g in metrics['instruction'] if all((slot,k) in metrics['instruction']
                                                                      for k in api.GOALS)}
            out['squares'] = dict(total=n//2,all_four=len(whole))
            metrics['squares'] = whole
            correct[menu,cond] = metrics
            if cond=='reset':
                need(not metrics['instruction'],'one answer cannot classify both outcomes')
            if cond!='fresh':
                out['fresh_vs_this'] = {k:change(correct[menu,'fresh'][k],v) for k,v in metrics.items()}
            by_menu[menu][cond] = out
            cross.append(metrics)
        cross_menu[cond] = {k:len(v&cross[1][k]) for k,v in cross[0].items()}
    return dict(schema='feedback-decision-score-v1',references=n*12,queries=len(answers),starts=n//2,
                online_retries=0,menus=by_menu,correct_under_both_menus=cross_menu)
