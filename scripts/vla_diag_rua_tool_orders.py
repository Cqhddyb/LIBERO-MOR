"""Balanced three-tool menus. Each first item is tested with both orders of its alternatives."""
if __package__:
    from . import vla_diag_rua_delegation as original
else:
    import vla_diag_rua_delegation as original

api = original.api
need = api.need
WORDS = original.WORDS
ORDERS = original.ORDERS + tuple((a,c,b) for a,b,c in original.ORDERS)


def ending(order):
    a,b,c = order
    return f'{a}, {b} or {c}.'


def grid(pairs):
    """Return all six menus. Indices 0..2 are the old rotation, 3..5 the matched swaps."""
    qs, cells = original.grid(pairs)
    for cell in cells:
        for label in api.VIEWS:
            for i in range(3):
                old = qs[cell[label,i]]
                suffix = ending(ORDERS[i])
                need(old['text'].endswith(suffix), 'unregistered menu')
                text = old['text'][:-len(suffix)] + ending(ORDERS[i+3])
                key = api.key(text,old['rgb'])
                question = dict(text=text,rgb=old['rgb'])
                need(qs.setdefault(key, question)==question, 'conflicting visible packet')
                cell[label,i+3] = key
        need(len(set(cell.values())) == 18, 'duplicate within a return pair')
    real = [cell[label,o] for cell in cells for label in api.VIEWS[:2] for o in range(6)]
    need(len(set(real)) == len(real), 'ambiguous physical state')
    return qs, cells
