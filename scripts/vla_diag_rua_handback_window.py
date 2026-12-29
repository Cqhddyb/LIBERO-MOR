"""First-object checks on a two-transfer tool. Never splice or infer an unobserved suffix."""
from collections import Counter
import re

if __package__:
    from . import vla_diag_rua_physical_tools as p
else:
    import vla_diag_rua_physical_tools as p

need = p.need
OUTCOMES = ('strict','no_dispatch','uncertain_first','wrong_bin','first_or_contact_late','second_missing')


def first(goal, streams):
    """A refers to the first object in the command, NOT necessarily the left object."""
    need(goal in p.GOALS and set(streams['atoms']) == set(p.ATOMS) and len(streams['fingers']) == 5,
         'incomplete monitor')
    atoms, fingers = streams['atoms'], streams['fingers']
    need(all(type(v) is str and re.fullmatch('[0-3]{560}',v) for v in (*atoms.values(),*fingers.values())),
         'incomplete tick stream')
    a,b = goal.split('-')
    opposite = 'ar' if a == 'ap' else 'ap'

    def hit(atom, t):
        return all(c in '13' for c in atoms[atom][t-10:t])

    def free(t):
        return all(v[t-10:t] == '0'*10 for v in fingers.values())

    ready, wrong = free(280) and hit(a,280), free(280) and hit(opposite,280)
    state = ('ambiguous' if wrong else 'ready') if ready else ('wrong_bin' if wrong else 'unconfirmed')
    held = free(560) and hit(a,560)
    return dict(at_return=state, first_at_end=held, strict=held and hit(b,560))


def diagnose(goal, chosen, options):
    """Use commands indexed by *object order*. options contains four physical time series."""
    need(set(options)==set(p.GOALS) and goal in options and (chosen is None or chosen in options),
         'all four physical alternatives required')
    start_solution = first(goal,options[goal])['strict']
    if chosen is None:
        return dict(outcome='no_dispatch',route='none',at_return='none',first_at_end=None,
                    same_start_alternative=start_solution)
    flags = first(goal,options[chosen])
    a,b = (x==y for x,y in zip(goal.split('-'),chosen.split('-'),strict=True))
    route = ('both' if b else 'first_only') if a else ('second_only' if b else 'neither')
    state = flags['at_return']
    if flags['strict']:
        reason = 'strict'
    elif state in ('unconfirmed','ambiguous'):
        reason = 'uncertain_first'
    elif state == 'wrong_bin':
        reason = 'wrong_bin'
    else:
        reason = 'second_missing' if flags['first_at_end'] else 'first_or_contact_late'
    return dict(outcome=reason,route=route,at_return=state,first_at_end=flags['first_at_end'],
                same_start_alternative=start_solution and not flags['strict'])


def summarize(rows):
    need(rows and all(r['outcome'] in OUTCOMES for r in rows),'empty or unknown outcome')
    def count(field):
        return dict(Counter(r[field] for r in rows))
    return dict(n=len(rows),outcomes={k:sum(r['outcome']==k for r in rows) for k in OUTCOMES},
                at_return=count('at_return'),route=count('route'),
                first_at_end=sum(r['first_at_end'] is True for r in rows),
                alternatives=dict(Counter(r['outcome'] for r in rows if r['same_start_alternative'])),
                joint=dict(Counter('/'.join([r['route'],r['at_return'],str(r['first_at_end']),r['outcome']])
                                   for r in rows)))


def grade(refs, bank, answers):
    """Stratify a fully validated set of archived visual choices; see audit288 for source checks."""
    inputs,lookup = p.visual.design(refs)
    need(set(answers)==set(inputs),'unmatched responses')
    results = {}
    for menu in p.visual.ALIASES:
        groups = {k:[] for k in ('total','original','exchanged','split','shared')}
        for ref in refs:
            slot,g = ref['slot'],ref['goal']
            for layout,sign in enumerate(ref['order']):
                pool = {t:bank[slot,layout,t] for t in p.swap.TOOLS}
                need(all(p.commands(r['goal'],sign)==t and r['scene']==ref['scene'] for t,r in pool.items()),
                     'different slot, order or tool')
                key = lookup[slot,g,menu,'real',layout]
                cmd = p.visual.decode(answers[key],menu)
                target = None if cmd=='INVALID' else pool[cmd]['goal']
                entry = diagnose(g,target,{r['goal']:r['streams'] for r in pool.values()})
                for k in ('total',('original','exchanged')[layout],'split' if g in p.swap.square.SPLIT else 'shared'):
                    groups[k].append(entry)
        results[menu] = {k:summarize(v) for k,v in groups.items()}
    return results
