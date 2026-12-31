"""Order diagnostics for a stateless, two-tool visual policy.

Run this in the trusted evaluator. Only send `prompt(...)` and the two RGB
images to the participant. Do not disclose the question index, history,
requested item id, initial gaps, expected tool, or the score. This probe
measures selection, not whether the chosen physical controller will succeed.
"""
from collections import Counter

if __package__:
    from . import vla_diag_atlas_ordered_alignment as task
else:
    import vla_diag_atlas_ordered_alignment as task

VERSION = 'paired-depth-order-v1'
TOOLS = ('near','far')
need = task.need


def menu(i):
    need(type(i) is int and 0 <= i < len(task.STARTS), 'unknown start')
    return TOOLS[::-1] if (i & 1) ^ ((i >> 1) & 1) else TOOLS


def prompt(i,j):
    instruction = task.generate(i,j)[0]['instruction']
    descriptions = {'near':'move the nearer one first, then the farther one',
                    'far':'move the farther one first, then the nearer one'}
    choices = '\n'.join('{"first":"'+v+'"} = '+descriptions[v] for v in menu(i))
    return (f'User: {instruction}.\nImages in order: external camera, wrist camera, both before any movement. '
            'Of the two objects to slide, one is nearer the robot base and one is farther away from the base. '
            'The object that must stay still is not a choice. Select the tool that performs the moves in the '
            'requested order. Near and far refer to the robot base, not the camera.\n'+choices+
            '\nCall one tool by returning its JSON object only, without explanation or Markdown.')


def resolve(gaps,choice):
    """Trusted executor only. Return the first movable object's index (0 or 1)."""
    need(task.valid_gaps(gaps) and choice in TOOLS,'ambiguous geometry or invalid tool')
    return int((gaps[0] > 0) != (choice == 'near'))


def bucket(rows):
    return dict(n=len(rows), correct=sum(r['correct'] for r in rows),
                near=sum(r['value']=='near' for r in rows), first_listed=sum(r['listed'] for r in rows))


def pair_stats(pairs):
    counts = Counter()
    for a,b in pairs:
        need(a['target'] != b['target'],'not an opposite-target pair')
        if a['value'] == b['value']:
            counts['always_'+a['value']] += 1
        else:
            counts['both_correct' if a['correct'] and b['correct'] else 'both_wrong'] += 1
    return dict(n=sum(counts.values()),**{k:counts[k] for k in
                ('both_correct','both_wrong','always_near','always_far')})


def score(gaps_by_index,answers):
    """`answers` maps request SHA to `near`/`far`; partial pairs are rejected.

    The benchmark wrapper pins the roster and measured gaps. For third-party
    subsets report the denominator, never treat omitted questions as evaluated.
    """
    need(type(gaps_by_index) is dict and gaps_by_index and type(answers) is dict,'missing answers')
    rows = {}
    for i,gaps in sorted(gaps_by_index.items()):
        order = menu(i)
        for j in (0,1):
            job = task.generate(i,j)[0]
            req = job['request']
            need(req in answers,'incomplete pair')
            value = answers[req]
            selected = resolve(gaps,value)
            target = 'near' if gaps[j] > 0 else 'far'
            side,offset = job['zones_mm']['slot_'+job['items'][j]][1], job['zones_mm']['slot_'+job['items'][j]][0]
            need((offset < job['zones_mm']['slot_'+job['items'][2]][0]) == (target == 'near'), 'inverted reset')
            rows[i,j] = dict(index=i, request=req, requested=j, selected=selected, correct=selected==j,
                             value=value, target=target, menu=order[0]+'_listed_first', listed=value==order[0],
                             room=job['room'], triple='--'.join(job['items']), semantic='--'.join(job['semantic']),
                             side='y+' if side > 0 else 'y-', layout=f'{side:+d}:{target}',
                             display='first' if j == i%2 else 'second')
    need(len(answers) == len(rows),'extra answer')
    events = list(rows.values())
    def split(k):
        return {v:bucket([r for r in events if r[k] == v]) for v in sorted({r[k] for r in events})}
    def flip(mask):
        return pair_stats((a,rows[i^mask,j]) for (i,j),a in rows.items() if i < i^mask and (i^mask,j) in rows)
    coverage = {}
    for meaning in sorted({r['semantic'] for r in events}):
        subset = [r for r in events if r['semantic']==meaning]
        rooms = {room:bucket([r for r in subset if r['room']==room]) for room in sorted({r['room'] for r in subset})}
        full = len(rooms)==4 and all(x['n']==4 for x in rooms.values())
        coverage[meaning] = dict(rooms=rooms, full=full,
                                 any_each=all(x['correct']>0 for x in rooms.values()) if full else None,
                                 all_each=all(x['correct']==4 for x in rooms.values()) if full else None)
    summary = dict(overall=bucket(events), language_pairs=pair_stats((rows[i,0],rows[i,1]) for i in gaps_by_index),
                   depth_and_menu=flip(1), depth_and_side=flip(3), coverage=coverage,
                   by={k:split(k) for k in ('room','triple','side','layout','target','menu','display')})
    return summary,events
