"""Score a full target-word 脳 destination cross without inflating repeated image counts.

A validated input ID must include all model-visible data. Each row is a single
choice; the score is not an episode outcome or evidence of visual grounding.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

if __package__:
    from .vla_diag_rua_completion import fraction
else:
    from vla_diag_rua_completion import fraction


@dataclass(frozen=True)
class Pick:
    question: str
    target: int
    destination: int
    answer: int | None

    def __post_init__(self):
        if (not isinstance(self.question,str) or not self.question or
                any(type(v) is not int or v not in (0,1) for v in (self.target,self.destination)) or
                (self.answer is not None and (type(self.answer) is not int or self.answer not in (0,1)))):
            raise ValueError('expected a bound binary pickup or an explicit invalid answer')


def score(quartets):
    """Each quartet shares the same image pair and opening; only two words vary."""
    unique,questions = {},{}
    for group in quartets:
        rows = list(group)
        if len(rows)!=4 or not all(isinstance(x,Pick) for x in rows):
            raise ValueError('four complete questions required')
        block = {(p.target,p.destination):p for p in rows}
        if len(block)!=4 or len({r.question for r in rows})!=4:
            raise ValueError('missing condition or duplicated question')
        for r in rows:
            if questions.setdefault(r.question,r)!=r:
                raise ValueError('inconsistent response to an identical question')
        unique[tuple(block[k].question for k in sorted(block))] = block
    if len(questions)!=4*len(unique):
        raise ValueError('overlapping but unequal image groups')
    words = Counter()
    receiver = Counter()
    perfect = 0
    for block in unique.values():
        perfect += all(p.answer==p.target for p in block.values())
        for k in (0,1):
            x,y = (block[t,k].answer for t in (0,1))
            label = ('invalid' if None in (x,y) else 'both_correct' if (x,y)==(0,1) else
                     'reversed' if (x,y)==(1,0) else f'constant_{x}')
            words[label] += 1
            x,y = (block[k,d].answer for d in (0,1))
            receiver['invalid' if None in (x,y) else 'changed' if x!=y else 'same'] += 1
    n = len(unique)
    return dict(distinct_inputs=len(questions),unique_image_sets=n,
                single=fraction(sum(r.target==r.answer for r in questions.values()),len(questions)),
                invalid=sum(r.answer is None for r in questions.values()),
                per_target=[fraction(sum(r.target==k and r.answer==k for r in questions.values()),2*n) for k in (0,1)],
                both_targets=fraction(words['both_correct'],2*n),target_pairs=dict(words),
                changed_with_destination_if_legal=fraction(receiver['changed'],2*n-receiver['invalid']),
                destination_pairs=dict(receiver),all_four=fraction(perfect,n))


def compare(pairs):
    """Ordered full-to-ablated inputs. Count changes; do not treat missing words as choices."""
    seen,ablated = set(),set()
    counts = Counter()
    assignments = {}
    for a,b in pairs:
        if not isinstance(a,Pick) or not isinstance(b,Pick) or (a.target,a.destination)!=(b.target,b.destination):
            raise ValueError('question changed with image')
        for x in (a,b):
            if assignments.setdefault(x.question,x)!=x:
                raise ValueError('different answers for a shared input')
        if a.question==b.question or a.question in seen or b.question in seen or a.question in ablated:
            raise ValueError('missing intervention or duplicate baseline')
        seen.add(a.question)
        ablated.add(b.question)
        if None in (a.answer,b.answer):
            counts['invalid'] += 1
        else:
            counts[('both_wrong','gain','loss','both_correct')[2*(a.answer==a.target)+(b.answer==b.target)]] += 1
    return dict(pairs=len(seen),unique_ablated=len(ablated),
                transitions={k:counts[k] for k in ('both_wrong','gain','loss','both_correct','invalid')},
                changed_if_legal=fraction(counts['gain']+counts['loss'],len(seen)-counts['invalid']))
