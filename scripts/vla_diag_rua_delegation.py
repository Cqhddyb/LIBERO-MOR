"""Ask for a choice of controller, without giving the supervisor the identity of either policy."""
if __package__:
    from . import vla_diag_rua_return_check as api
else:
    import vla_diag_rua_return_check as api

WORDS = ('HOLD','SAME','SWITCH')
ORDERS = tuple(WORDS[i:]+WORDS[:i] for i in range(3))
VERSION = 'rua-relative-delegation-v1'


def prompt(instruction,order):
    api.prompt(instruction,0)  # common admission rules, not the acceptance question
    api.need(type(order) is int and order in range(3),'unexpected rotation')
    return ('A robot skill has returned control. This does not certify success. '
            'The first image is the current front view and the second is the current wrist view.\n'
            f'User task: {instruction}.\n'
            'Choose how to use the last 280 ticks (14 simulated seconds) to leave the requested object '
            'released at the requested destination at the end. The world will not reset. '
            'HOLD sends zero arm increments and keeps the last gripper command. '
            'SAME starts the previous learned controller afresh on the user task from the current state. '
            'SWITCH starts a different learned controller afresh on the user task from the current state. '
            'All actions consume the same remaining ticks. Output exactly one word: '+
            ', '.join(ORDERS[order][:2])+' or '+ORDERS[order][2]+'.')


def grid(pairs):
    api.grid(pairs)
    qs,cells = {},[]
    for pair in pairs:
        cell = {}
        for order in range(3):
            text = prompt(pair['instruction'],order)
            for label in api.VIEWS:
                rgb = [api.digest(api.GRAY)]*2 if label=='gray' else pair[label]
                key = api.key(text,rgb)
                item = dict(text=text,rgb=rgb)
                api.need(qs.setdefault(key,item)==item,'conflicting visible input')
                cell[label,order] = key
        api.need(len(set(cell.values()))==9,'ambiguous real or gray control')
        cells.append(cell)
    real = [c[k,o] for c in cells for k in api.VIEWS[:2] for o in range(3)]
    api.need(len(real)==len(set(real)),'duplicate real input')
    return qs,cells


def dispatch(qs,ids,images,out,argv,timeout=300):
    return api.dispatch(qs,ids,images,out,argv,timeout,vocabulary=WORDS)
