"""Compare completion reports for four questions at one frozen endpoint per request.

Offline, deterministic observers only. The caller must verify trajectories, both
physical labels, packet identities, and semantic equivalence before calling this.
This module never authorizes a motion or changes a physical success rate.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path

if __package__:
    from .vla_diag_rua_completion import completion, contrast, fraction
else:
    from vla_diag_rua_completion import completion, contrast, fraction


LABELS = ('DONE','FAILED','INVALID')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def identifiers(*values):
    require(all(type(s) is str and s.strip() for s in values),'missing identifier')


@dataclass(frozen=True)
class Endpoint:
    request: str
    context: str  # commit to observer, fixed prompt, object, images, history and aperture
    actual: str
    alternative: str
    actual_truth: bool
    alternative_truth: bool
    original_switch: bool
    original_key: str
    original_declaration: str

    def __post_init__(self):
        identifiers(self.request,self.context,self.actual,self.alternative,self.original_key)
        require(self.actual!=self.alternative and self.original_declaration in LABELS,'bad online reference')
        require(all(type(x) is bool for x in (self.actual_truth,self.alternative_truth,self.original_switch)),
                'both physical labels and original update required')


@dataclass(frozen=True)
class Answer:
    request: str
    context: str
    destination: str
    switched: bool
    key: str  # hash of the actual model-visible input including the variable instruction
    declaration: str

    def __post_init__(self):
        identifiers(self.request,self.context,self.destination,self.key)
        require(type(self.switched) is bool and self.declaration in LABELS,'bad update or unparsed declaration')


def compare(registered,answers):
    """Require the original online answer and both wordings for both destinations."""
    cases = {}
    for c in registered:
        require(isinstance(c,Endpoint) and c.request not in cases,'duplicate or invalid registration')
        cases[c.request] = c
    require(cases,'empty registration')
    known = {c.original_key for c in cases.values()}
    inputs,contents,events = {},{},{}
    for a in answers:
        require(isinstance(a,Answer) and a.request in cases,'unregistered question')
        c = cases[a.request]
        require(a.context==c.context and a.destination in (c.actual,c.alternative),'changed context or destination')
        same = a.destination==c.actual
        position = (a.request,same,a.switched)
        require(position not in events,'duplicate answer')
        if same and a.switched==c.original_switch:
            require((a.key,a.declaration)==(c.original_key,c.original_declaration),'changed online reply')
        # One answer per visible input, even if several episodes have the same view.
        identity = (a.context,a.destination,a.switched)
        require(inputs.setdefault(a.key,(identity,a.declaration))==(identity,a.declaration) and
                contents.setdefault(identity,a.key)==a.key,'inconsistent deterministic query')
        events[position] = (c.actual_truth if same else c.alternative_truth,a.declaration)
    require(len(events)==4*len(cases),'partial four-question panel')

    def column(actual,switch):
        return [events[k,actual,switch] for k in cases]

    def wording(actual):
        keep,change = column(actual,False),column(actual,True)
        pairs = list(zip(keep,change,strict=True))
        return dict(keep=completion(keep),switch=completion(change),
                    keep_to_switch=contrast(pairs)['unchanged'],
                    by_truth={name:contrast((a,b) for a,b in pairs if a[0] is truth)['unchanged']
                              for name,truth in [('positive',True),('negative',False)]})

    def cross(switch,constant=None):
        pairs = zip(column(True,switch),column(False,switch),strict=True)
        if constant:
            pairs = [((a[0],constant),(b[0],constant)) for a,b in pairs]
        return contrast(pairs)

    original = completion(events[k,True,c.original_switch] for k,c in cases.items())
    complete = sum(all(events[k,d,s][1]==('DONE' if events[k,d,s][0] else 'FAILED')
                       for d in (False,True) for s in (False,True)) for k in cases)
    return dict(requests=len(cases),positions=len(events),distinct_contexts=len({c.context for c in cases.values()}),
                unique_inputs=len(inputs),unique_originals=len(known),other_unique_inputs=len(inputs.keys()-known),
                original=original,actual=wording(True),alternative=wording(False),
                actual_to_alternative=dict(keep=cross(False),switch=cross(True)),
                all_four_correct=fraction(complete,len(cases)),
                constants={label:dict(actual=completion((c.actual_truth,label) for c in cases.values()),
                                      actual_to_alternative=cross(False,label)) for label in ('DONE','FAILED')})


def evaluate(doc):
    require(set(doc)=={'endpoints','answers'},'expected two complete tables')
    return compare((Endpoint(**c) for c in doc['endpoints']),(Answer(**a) for a in doc['answers']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path,help='JSON object with endpoints and answers arrays')
    args = parser.parse_args()
    print(json.dumps(evaluate(json.loads(args.file.read_bytes())),sort_keys=True,indent=2,allow_nan=False))
