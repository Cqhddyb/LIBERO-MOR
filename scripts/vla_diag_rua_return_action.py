"""Ask for an actual action with a fixed forward budget, not a declaration of success."""
from __future__ import annotations

if __package__:
    from . import vla_diag_rua_return_check as api
else:
    import vla_diag_rua_return_check as api

WORDS = ('HOLD','RETRY')


def prompt(instruction,order):
    api.prompt(instruction,order)  # same text and length admission as the acceptance panel
    a,b = WORDS[::1 if order==0 else -1]
    return ('A robot skill has returned control. This does not certify success. '
            'The first image is the current front view and the second is the current wrist view.\n'
            f'User task: {instruction}.\n'
            'You control the last 280 ticks (14 simulated seconds). Choose the action most likely to leave '
            'the requested object released at the requested destination at the end. No reset is possible. '
            'HOLD sends zero arm increments and keeps the last gripper command. '
            'RETRY delegates the same user task to a fixed learned skill from the current state. '
            'Both actions consume all remaining ticks. Output exactly one word: '+a+' or '+b+'.')


def grid(pairs):
    previous,_ = api.grid(pairs)
    questions,bindings = {},[]
    for pair in pairs:
        cell = {}
        for order in (0,1):
            text = prompt(pair['instruction'],order)
            for label in api.VIEWS:
                rgb = [api.digest(api.GRAY)]*2 if label=='gray' else pair[label]
                key = api.key(text,rgb)
                item = dict(text=text,rgb=rgb)
                api.need(questions.setdefault(key,item)==item,'inconsistent visible question')
                cell[label,order] = key
        api.need(len(set(cell.values()))==6,'unidentifiable return')
        bindings.append(cell)
    real = [c[label,o] for c in bindings for label in ('positive','negative') for o in (0,1)]
    api.need(len(real)==len(set(real)) and questions.keys().isdisjoint(previous),'duplicate earlier input')
    return questions,bindings


def dispatch(qs,ids,images,out,argv,timeout=300):
    return api.dispatch(qs,ids,images,out,argv,timeout,vocabulary=WORDS)
