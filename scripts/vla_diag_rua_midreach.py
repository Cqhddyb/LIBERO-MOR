"""Mid-reach relocation: evaluator-only scene, external offset and tool contrasts.

The RUA supervisor gets only the original instruction and two native RGBs. Never
pass the simulator, these functions, a task index or a movement flag to a worker.
"""
if __package__:
    from . import vla_diag_atlas_distractor_alignment as scene
else:
    import vla_diag_atlas_distractor_alignment as scene

need = scene.need
VERSION = 'midreach-relocation-v1'
INDICES = (0, 3, 5, 6, 8, 11, 13, 14)
EVENTS = ('sham', 'a', 'b')
TOOLS = ('keep', 'redirect')
BEFORE, RETURN, SHIFT_UM = 12, 16, 90000


def generate(index, role):
    need(type(index) is int and index in INDICES, 'unknown relocation layout')
    job, text = scene.generate(index, role)
    job.update(seed=378000 + index)
    del job['request']
    job['request'] = scene.atlas.sha(scene.atlas.canonical(
        [VERSION, job, BEFORE, RETURN, SHIFT_UM, 20, scene.TICKS, scene.WALL_NS]))
    return job, text


def shift(index, event):
    """Exact external intervention, not the observed displacement of a body."""
    need(event in EVENTS, 'unknown external change')
    j = EVENTS.index(event) - 1
    job, _ = generate(index, 0)
    y = [job['zones_mm']['slot_' + name][1] for name in job['items']]
    need(abs(y[0]) == 125 and y[0] == -y[1] and y[2] == 0, 'layout drift')
    return [(SHIFT_UM if y[k] > 0 else -SHIFT_UM) if j == k else 0 for k in range(3)]


def corrected(rows, index, event):
    """Keep all pre-event errors, contact ticks, x, z, tilt and post-event residuals."""
    scene.base.slide.validate(rows)
    delta = shift(index, event)
    for t, row in enumerate(rows[:RETURN]):
        need(row[12:15] == [0, 0, 7], 'contact or loss of support before hand-back')
        if t == BEFORE:
            for j, dy in enumerate(delta):
                k = 4*j + 1
                need(abs(row[k] - rows[t-1][k] - dy) <= 1000, 'missing or unexpected jump')
    out = [row[:] for row in rows]
    for row in out[BEFORE:]:
        for j, dy in enumerate(delta):
            row[4*j+1] -= dy
    return out


def judge(rows, index, event, gap_um):
    adjusted = corrected(rows, index, event)
    return [scene.score(adjusted, gap_um, j) for j in (0, 1)]


def condition(event, role):
    need(event in EVENTS and type(role) is int and role in (0, 1), 'bad role or event')
    if event == 'sham':
        return 'sham'
    return 'target' if EVENTS.index(event) == role + 1 else 'reference'


def contrast(keep, redirect):
    need(type(keep) is type(redirect) is bool, 'unverified branch')
    return ('both' if keep else 'redirect_only') if redirect else ('keep_only' if keep else 'neither')
