"""Offline first-return choices. No second answer, execution, or live score is inferred.

The caller authenticates both question logs and all measured paths. Use decide()
on readouts only. Match to control outcomes separately, after making the decisions.
"""
from collections import Counter

if __package__:
    from . import vla_diag_rua_paired_utility as utility, vla_diag_rua_switch_test as switch
else:
    import vla_diag_rua_paired_utility as utility, vla_diag_rua_switch_test as switch

probe = utility.probe
need = probe.require
RULES = ('retry', 'mismatch', 'composed')
AXES = ('fixed_instruction', 'fixed_images')


def decide(location, answers):
    """Only literal answers; location is shared between both goals for one frame."""
    need(type(answers) is dict and set(answers)==set(probe.FIELDS)-{'location'}, 'wrong questions')
    fields = dict(answers, location=location)
    need(all(type(d) is dict and set(d)==set(probe.CODES) for d in fields.values()), 'incomplete coding')
    result = {}
    for code in probe.CODES:
        v = {k:probe.decode(d[code],code) for k,d in fields.items()}
        a,b = v['location'],v['intent']
        v['composed'] = None if a is None or b is None else a!=b
        result[code] = v
    return result


def _panels(refs):
    need(refs, 'no references')
    keys = {switch.key(q) for q in refs}
    slots = sorted({s for s,b,g in keys})
    need(len(keys)==len(refs) and keys=={(s,b,g) for s in slots for b,g in utility.AXES}, 'incomplete square')
    # Indices are used for grouping, not by the decision rule.
    pos = {switch.key(q):i for i,q in enumerate(refs)}
    for q in refs:
        need(q['start'] in switch.STATES and set(q['paths'])==set(switch.OUTCOMES) and
             all(v in switch.AVAILABLE for v in q['paths'].values()), 'bad reference')
    axes = dict(fixed_instruction=[[pos[s,b,g] for b in switch.GOALS] for s in slots for g in switch.GOALS],
                fixed_images=[[pos[s,b,g] for g in switch.GOALS] for s in slots for b in switch.GOALS])
    for name,pairs in axes.items():
        for i,j in pairs:
            x,y = refs[i],refs[j]
            same_image = name=='fixed_images'
            need((x['text']!=y['text'])==same_image and (x['images']==y['images'])==same_image and
                 (x['prefix']==y['prefix'])==same_image, 'misaligned frame or goal')
            if same_image:
                need({x['start'],y['start']}=={'ready','wrong_bin'} or
                     x['start']==y['start'] in probe.UNKNOWN, 'inconsistent physical labels')
    return axes


def _errors(refs,values):
    # The two bins are exhaustive only when the first object's position is confirmed.
    d = Counter(dict.fromkeys(('both_correct','both_wrong','location_wrong','intent_wrong','invalid','unknown'),0))
    for q,v in zip(refs,values,strict=True):
        if q['start'] in probe.UNKNOWN:
            d['unknown'] += 1
        elif v['composed'] is None:
            d['invalid'] += 1
        else:
            wanted = q['goal'].split('-')[0]=='ar'
            wrong = q['start']=='wrong_bin'
            loc_error = v['location']!=(wanted!=wrong)
            goal_error = v['intent']!=wanted
            d[('both_correct','location_wrong','intent_wrong','both_wrong')[int(loc_error)+2*int(goal_error)]] += 1
            need((loc_error==goal_error)==(v['composed']==wrong),'comparison error accounting')
    return dict(d)


def _matched(refs,choices,m):
    cells,passed = [],[]
    for q,c in zip(refs,choices,strict=True):
        wait = q['paths'][m] in ('either','wait_only')
        retry = q['paths'][m] in ('either','retry_only')
        cells.append((q['start'],wait,retry,c))
        passed.append(c is not None and (retry if c else wait))
    totals = utility.counts(cells)
    need(totals['matched']==sum(passed), 'matched count drift')
    return totals,passed


def _pairs(pairs,eligible,choices,passed):
    required = {}
    for code in probe.CODES:
        required[code] = set()
        d = choices[code]
        for k,(ready,wrong) in enumerate(eligible):
            if d[ready] is False and d[wrong] is True:
                required[code].add(k)
            need((k in required[code])==(passed[code][ready] and passed[code][wrong]), 'wrong selected arm')
    n = len(eligible)
    result = dict(pairs=len(pairs),required=n,both_codes=len(set.intersection(*required.values())))
    for code in probe.CODES:
        d,h = choices[code],passed[code]
        count = len(required[code])
        result[code] = dict(matched_both=sum(h[i] and h[j] for i,j in pairs),
                            wait_on_ready=sum(d[i] is False for i,j in eligible),
                            retry_on_wrong=sum(d[j] is True for i,j in eligible),
                            invalid_pair=sum(d[i] is None or d[j] is None for i,j in eligible),
                            correct_switch=count,rate=count/n if n else None)
    return result


def summarize(locations, questions, refs):
    """Input keys are ordered view digests (locations) and (view,text) digests (questions).

    refs are from vla_diag_rua_switch_test.reference with a trusted four-arm table.
    Both decisions and denominators are defined before joining them.
    """
    need(set(locations)=={f for f,t in questions} and len(questions)==2*len(locations),'wrong location panel')
    decisions = {(f,t):decide(locations[f],a) for (f,t),a in questions.items()}
    axes = _panels(refs)
    keys = [(q['images'],q['text']) for q in refs]
    need(set(keys)==set(decisions) and len(keys)==len(decisions), 'wrong question panel')
    masks = {}
    for m in switch.OUTCOMES:
        for name,pairs in axes.items():
            masks[m,name] = [(i,j) if refs[i]['start']=='ready' else (j,i) for i,j in pairs
                             if switch.category(refs[i],refs[j],m)=='must_switch']
    values = {c:[decisions[k][c] for k in keys] for c in probe.CODES}
    errors = {c:_errors(refs,v) for c,v in values.items()}
    results = {}
    for rule in RULES:
        choices = {c:[a[rule] for a in v] for c,v in values.items()}
        groups = {}
        for state in switch.STATES:
            ids = [i for i,q in enumerate(refs) if q['start']==state]
            groups[state] = dict(n=len(ids))
            for c,d in choices.items():
                groups[state][c] = dict(retry=sum(d[i] is True for i in ids),invalid=sum(d[i] is None for i in ids))
        outcomes = {}
        for m in switch.OUTCOMES:
            totals,passed = {},{}
            for c,d in choices.items():
                totals[c],passed[c] = _matched(refs,d,m)
            outcomes[m] = dict(totals=totals,**{name:_pairs(pairs,masks[m,name],choices,passed)
                                                for name,pairs in axes.items()})
        results[rule] = dict(by_start=groups,outcomes=outcomes)
    return dict(schema='rua-offline-composed-first-choice-v1',positions=len(keys),frames=len(locations),
                controls=switch.pin(sorted(refs,key=switch.key)),composition_errors=errors,rules=results,
                prescribed_second_route=True,live_score=None)
