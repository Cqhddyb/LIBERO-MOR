"""Score an optional retry readout on crossed instructions and return frames.

Inputs are evaluator-side only. No threshold fitting, action substitution or new SR.
"""
from collections import defaultdict
from fractions import Fraction
from math import isfinite
from statistics import median


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def summarize(rows):
    """Exactly two prompt IDs × two ordered-frame IDs per reset. Use logits=None on every row if unavailable."""
    blocks = defaultdict(dict)
    measured = set()
    fields = {'reset','instruction','frames','state','answer','logits'}
    for row in rows:
        need(type(row) is dict and set(row)==fields and
             all(type(row[k]) is str and row[k].strip() for k in ('reset','instruction','frames')),
             'missing identity')
        key = row['instruction'],row['frames']
        matrix = blocks[row['reset']]
        need(key not in matrix,'duplicate cell')
        state,answer,z = row['state'],row['answer'],row['logits']
        need(state in ('ready','wrong_bin','ambiguous','unconfirmed') and answer in ('true','false','INVALID'),
             'unknown label')
        measured.add(z is not None)
        gap = None
        if z is not None:
            need(type(z) is list and len(z)==2 and all(type(v) in (float,int) and isfinite(v) for v in z),
                 'expected finite [false, true] scores')
            gap = Fraction(z[1])-Fraction(z[0])
            need(answer==('INVALID' if not gap else 'true' if gap>0 else 'false'),'inconsistent action')
        matrix[key] = state,answer,gap
    need(blocks and len(measured)==1,'no resets or selective score disclosure')
    scored = True in measured

    def stats(values):
        if not scored:
            return None
        return dict(n=len(values),positive=sum(x>0 for x in values),tied=values.count(0),
                    negative=sum(x<0 for x in values),median=float(median(values)) if values else None)

    def axis(groups):
        unknown = same = correct = eligible = positive_both = complete = 0
        changes = []
        for group in groups:
            before = len(changes)
            paired = 0
            for x,y in group:
                if any(cell[0] not in ('ready','wrong_bin') for cell in (x,y)):
                    unknown += 1
                    continue
                if x[0]==y[0]:
                    same += 1
                    continue
                paired += 1
                eligible += 1
                good,bad = (x,y) if x[0]=='ready' else (y,x)
                correct += good[1]=='false' and bad[1]=='true'
                if scored:
                    changes.append(bad[2]-good[2])
            complete += paired==2
            if scored and paired==2:
                positive_both += min(changes[before:])>0
        need(unknown+same+eligible==2*len(groups),'pair count')
        return dict(pairs=2*len(groups),unresolved=unknown,same_state=same,eligible=eligible,
                    both_actions_correct=correct,delta=stats(changes),eligible_resets=complete,
                    positive_twice=positive_both if scored else None)

    pictures,text,interaction = [],[],[]
    complete = 0
    for block in blocks.values():
        prompts = sorted({p for p,f in block})
        frames = sorted({f for p,f in block})
        need(len(prompts)==len(frames)==2 and len(block)==4,'not a 2x2 panel')
        pictures.append([[block[p,f] for f in frames] for p in prompts])
        text.append([[block[p,f] for p in prompts] for f in frames])
        if all({cell[0] for cell in pair}=={'ready','wrong_bin'} for pair in pictures[-1]+text[-1]):
            complete += 1
            if scored:
                interaction.append(sum(z if s=='wrong_bin' else -z for s,_,z in block.values()))
    return dict(resets=len(blocks),positions=4*len(blocks),readout_available=scored,
                fixed_instruction=axis(pictures),fixed_frames=axis(text),crossed_resets=complete,
                crossed_gap=stats(interaction))
