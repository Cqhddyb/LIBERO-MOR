"""Atlas reference choice: wider access lane, unchanged seed, instruction and judge."""
if __package__:
    from . import vla_diag_atlas_reference_choice as narrow
else:
    import vla_diag_atlas_reference_choice as narrow

VERSION = 'atlas-reference-clearance-v1'
STARTS = tuple((room, pair, mover, 215 if side > 0 else -215, delta)
               for room, pair, mover, side, delta in narrow.STARTS)
atlas, slide, need = narrow.atlas, narrow.slide, narrow.need
TICKS, WALL_NS, score = narrow.TICKS, narrow.WALL_NS, narrow.score


def _region(table, name, x, y, h):
    rect = ' '.join(f'{v/1000:.3f}' for v in (x-h, y-h, x+h, y+h))
    return f'    ({name} (:target {table}) (:ranges (({rect}))))'


def generate(index, reference):
    """Change only two lateral slots. The old request and BDDL hashes must not survive."""
    job, text = narrow.generate(index, reference)
    room, pair, _, side, _ = STARTS[index]
    table = atlas.ARENAS[room][1]
    for ref, y in zip(pair, (side, -side), strict=True):
        name = 'slot_'+ref
        x, old, h = job['zones_mm'][name]
        before = _region(table, name, x, old, h)
        need(text.count(before) == 1 and abs(old) == 140 and abs(old-y) == 75, 'bad initial lane')
        text = text.replace(before, _region(table, name, x, y, h))
        job['zones_mm'][name] = [x, y, h]
    job.pop('request')
    job['bddl'] = atlas.sha(text)
    job['request'] = atlas.sha(atlas.canonical([VERSION, job, 20, TICKS, WALL_NS]))
    return job, text
