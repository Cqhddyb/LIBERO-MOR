"""Remove the button-order component of a margin without changing any discrete choice."""
from collections import Counter, defaultdict
from statistics import median

from exam124 import check_reply, e, native, need
from vla_diag_rua_visual import answer, rate


def paired_margins(cells):
    by_order = defaultdict(dict)
    for group,land,want,first,delta in cells:
        key = group,land,want
        need(first not in by_order[key] and first in ('open','keep') and land in ('plate','basket')
             and want in ('plate','basket'),'malformed contrast')
        by_order[key][first] = delta
    need(by_order and all(set(p)=={'open','keep'} for p in by_order.values()),'missing button reversal')
    values = defaultdict(dict)
    for (group,land,want),p in by_order.items():
        values[group,want][land==want] = (p['open']-p['keep'])/2
    groups = {g for g,_ in values}
    need(len(values)==len(groups)*2 and all(set(v)=={True,False} for v in values.values()),'missing contrast')
    bins = Counter('correct' if x[True]>x[False] else 'reversed' if x[True]<x[False] else 'tied'
                   for x in values.values())
    return dict(n=len(values),**{k:bins[k] for k in ('correct','reversed','tied')})


def results(spec,native_choices,doc):
    raw = [r['reply'] for r in doc['records']]
    margins,choices,agreement,invalid,top = [],[],[],[],[]
    for job,reply,free in zip(spec['jobs'],raw,native_choices,strict=True):
        b = check_reply(job,reply)
        choices.append(b)
        if job['kind']!='visual':
            continue
        s = spec['states'][job['index']]
        land,want,first = s['landing'],job['want'],job['first']
        margins.append((s['group'],land,want,first,reply['a']-reply['b']))
        top.append(reply['top_in_ab'])
        if free=='INVALID':
            invalid.append(b==answer(land,want,first))
        else:
            agreement.append(free==b)
    audit = native.decisions(spec,choices)
    need(len(margins)==24 and len(invalid)+len(agreement)==24,'visual denominator changed')
    return dict(restricted=audit,visual_score_order=paired_margins(margins),
                visual_native_valid_agreement=rate(agreement),visual_correct_given_native_invalid=rate(invalid),
                visual_top_in_ab=rate(top),inputs=sum(r['input_tokens'] for r in raw),
                unique_forwards=len(raw),median_ms=median(r['ms'] for r in raw))
