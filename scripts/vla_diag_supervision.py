"""Coverage of *sampled supervision* within one independently audited training stage.

Not a detector of visual familiarity or pretraining exposure. Callers authenticate
training records, check completeness and map the actual sampler to their examples.
Only the target of the supervised action counts here, never a bystander.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import re


def need(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Example:
    source: str
    start: str
    template: str
    target: str
    layout: str

    def __post_init__(self):
        need(all(isinstance(s,str) and s.strip()==s and s for s in vars(self).values()),'missing supervision key')

    def keys(self):
        return dict(template=(self.template,),target=(self.target,),
                    target_in_layout=(self.source,self.template,self.target,self.layout),
                    source_start=(self.source,self.start))


class Stage:
    """An explicit stage and snapshot boundary. A missing record is not automatically a negative."""
    def __init__(self,*,stage,weights,evidence,complete,samples,expected):
        need(isinstance(stage,str) and stage.strip()==stage and stage,'unknown stage')
        need(all(isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) and len(set(x))>1
                 for x in [weights,evidence]),'expected non-placeholder weights and evidence digests')
        need(type(complete) is bool and type(expected) is int and expected>0,'missing sampler budget')
        self.stage,self.weights,self.complete = stage,weights,complete
        self.counts = Counter()
        self.n = 0
        rows = []
        seen = set()
        for example,count in samples:
            need(isinstance(example,Example) and example not in seen and type(count) is int and count>0,
                 'combine repetitions before indexing, count actual positive exposures')
            rows.append([vars(example),count])
            seen.add(example)
            for scope,key in example.keys().items():
                self.counts[scope,key] += count
            self.n += count
        need(self.n<=expected and (not complete or self.n==expected),'missing or extra sampled positions')
        self.pin = digest(dict(stage=stage,weights=weights,evidence=evidence,complete=complete,
                               expected=expected,counts=sorted(rows,key=digest)))

    def lookup(self,example,*,weights):
        need(weights==self.weights and isinstance(example,Example),'unmatched snapshot or evaluation')
        def evidence(n):
            status = 'observed' if n else ('absent_in_stage' if self.complete else 'unknown')
            return dict(status=status,count=n if status!='unknown' else None)
        return {scope:evidence(self.counts[scope,key]) for scope,key in example.keys().items()}


def paired(flags):
    """Do not let matched losses and gains silently cancel in two success rates."""
    rows = list(flags)
    need(all(type(a) is bool and type(b) is bool for a,b in rows),'a paired outcome is missing')
    return dict(n=len(rows),before=sum(a for a,b in rows),after=sum(b for a,b in rows),
                lost=sum(a and not b for a,b in rows),gained=sum(b and not a for a,b in rows))
