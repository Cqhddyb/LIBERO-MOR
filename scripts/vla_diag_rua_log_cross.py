"""Cross two displayed tool requests at fixed terminal evidence. Use only verified physical labels."""
from __future__ import annotations

from collections import Counter

if __package__:
    from .vla_diag_rua_completion import completion, fraction
else:
    from vla_diag_rua_completion import completion, fraction

ARMS = ('MM', 'MX', 'XM', 'XX')
PAIRS = {'package': (('MM','XM'), ('MX','XX')), 'destination': (('MM','MX'), ('XM','XX'))}


def score(events):
    """One event per condition: (verified success, {MM,MX,XM,XX: terminal declaration}).

    M means the displayed field matches the updated user goal; X is its opposite.
    The first field specifies package. This method never awards a physical score.
    """
    rows = list(events)
    for y, answers in rows:
        if type(y) is not bool or set(answers) != set(ARMS) or any(
                word not in ('DONE', 'FAILED', 'INVALID') for word in answers.values()):
            raise ValueError('one physical label and four complete answers required')

    def target(y):
        return 'DONE' if y else 'FAILED'

    def flip(a, b):
        # From a matching word to a non-matching word, other field unchanged.
        counts = Counter((x[a], x[b]) for y, x in rows)
        legal = sum(n for pair, n in counts.items() if 'INVALID' not in pair)
        gains = sum(x[a] != target(y) and x[b] == target(y) for y, x in rows)
        losses = sum(x[a] == target(y) and x[b] != target(y) for y, x in rows)
        return dict(n=len(rows), invalid_pairs=len(rows)-legal,
                    changed_if_legal=fraction(counts['DONE','FAILED']+counts['FAILED','DONE'], legal),
                    both_correct=sum(x[a] == x[b] == target(y) for y, x in rows), gains=gains, losses=losses,
                    changes={u+'->'+v:n for (u,v), n in sorted(counts.items())})

    return dict(conditions=len(rows), by_display={a:completion((y, x[a]) for y,x in rows) for a in ARMS},
                matched_to_crossed={axis:{a+'->'+b:flip(a,b) for a,b in pairs} for axis,pairs in PAIRS.items()},
                all_correct=sum(all(w == target(y) for w in x.values()) for y,x in rows),
                invariant=sum(len(set(x.values())) == 1 for _,x in rows),
                any_invalid=sum('INVALID' in x.values() for _,x in rows),
                answers=dict(Counter(' '.join(x[a] for a in ARMS) for _,x in rows)))
