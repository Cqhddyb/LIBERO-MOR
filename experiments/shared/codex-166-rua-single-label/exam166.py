"""Pair the new single-label session with 164 without resubmitting mixed menus."""
import panel166 as panel
from panel166 import old, encode, need, sha, skill, tree
from exam164 import endpoint, MODELS
import card164

PIN='0a7a00bad111b018191bd7b7f9cdea39c0c8d07a4a98225f58cbe4dba52afb60'
single=old.MenuSession(panel,PIN)
seal=single.seal
dispatch=single.dispatch


def pilots(docs):
    pin=single.pilots(docs)
    previous,_=card164.load()
    for m in MODELS:
        need(old.gate(m,previous[m]['gate'])==old.gate(m,docs[m]['gate']),'different synthetic endpoint')
    return pin


def build(pilot,rest):
    pilots(pilot)
    report=single.build(pilot,rest)
    prior=card164.check()
    report['mixed']={name:prior[name] for name in ('pilot','rest')}
    a,b=card164.load()
    for model,data in report['results'].items():
        def answers(first,remaining):
            return {r['question']:r['answer'] for r in first[model]['rows']+remaining[model]['rows']}
        data['mixed_to_single']=panel.compare(answers(a,b),answers(pilot,rest))
        data['previous_input_tokens']=prior['results'][model]['input_tokens']
    return report
