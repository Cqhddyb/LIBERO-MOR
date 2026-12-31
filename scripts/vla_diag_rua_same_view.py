"""Same-view intention diagnostic. Trusted scorer only; never send metadata to the policy.

Two questions per image pair, not two executions. Each tool describes the position
of the named object, NOT whether to continue an unrelated arm movement on screen.
"""
from collections import Counter, defaultdict
from itertools import product

ACCESS = ('visual', 'sensor')
EVENTS = ('sham', 'a', 'b')
TOOLS = ('keep', 'redirect')
MENU = {
    'keep': '{"tool":"keep"} = use the original position of the object the user wants to slide',
    'redirect': '{"tool":"redirect"} = update its position 9 cm sideways toward the outer table edge',
}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def prompt(instruction, flip, message=None):
    """No event metadata, arm identity, trial tags or personalized menus."""
    need(type(instruction) is str and instruction.isascii() and '\n' not in instruction and
         type(flip) is bool, 'bad instruction or option order')
    extra = ''
    if message is not None:
        need(type(message) is str and message.isascii() and '\n' not in message, 'invalid auxiliary message')
        extra = f'Independent object tracker: {message}\n'
    options = '\n'.join(MENU[t] for t in (TOOLS[::-1] if flip else TOOLS))
    return (f'User: {instruction}.\nThe images show BEFORE and NOW, in order. Ignore the arm: it may be '
            'reaching for a different object. A person may have moved one object sideways away from the '
            'middle of the table.\n'+extra+'Prepare the requested slide, not the reach shown. Redirect only '
            'if the object the user wants to slide has moved. If nothing moved or only the reference moved, '
            'keep the original position.\n'+options+'\nReturn just one tool JSON object. No explanation or Markdown.')


def flow(left, right):
    need(left and left.keys()==right.keys(), 'different panels')
    counts = Counter((left[k],right[k]) for k in left)
    return dict(n=len(left),retained=counts[True,True],gained=counts[False,True],
                lost=counts[True,False],neither=counts[False,False])


def all_ok(scores, drop):
    groups = defaultdict(list)
    for idx,ok in scores.items():
        groups[tuple(v for j,v in enumerate(idx) if j not in drop)].append(ok)
    return {k:all(items) for k,items in groups.items()}


def count(vals):
    return dict(passed=sum(vals.values()),n=len(vals))


def _panel(actions):
    # tuple index: (reset, reaching arm role, event, requested role)
    classes = ('both_correct','reversed','both_keep','both_redirect','invalid')
    moves = dict.fromkeys(classes,0)
    correctness = {}
    choice_counts = {name:dict.fromkeys((*TOOLS,'invalid'),0) for name in ('target','reference','sham')}
    for k,v in actions.items():
        _,_,e,r = k
        cond = 'sham' if e=='sham' else 'target' if e==EVENTS[r+1] else 'reference'
        choice_counts[cond][v or 'invalid'] += 1
        correctness[k] = v==('redirect' if cond=='target' else 'keep')
    pairs = all_ok(correctness,{3})
    changed = {k:v for k,v in pairs.items() if k[2]!='sham'}
    for k,ok in changed.items():
        a,b = (actions[(*k,r)] for r in (0,1))
        name = ('invalid' if None in (a,b) else 'both_'+a if a==b else 'both_correct' if ok else 'reversed')
        moves[name] += 1
    match = {same:{(i,e,r):v for (i,h,e,r),v in correctness.items() if (h==r)==same} for same in (True,False)}
    result = dict(questions=count(correctness),options=choice_counts,changed_pairs=moves,
                  static_pairs=count({k:v for k,v in pairs.items() if k[2]=='sham'}),
                  by_intent=count(all_ok(correctness,{2})),both_intents=count(all_ok(correctness,{2,3})),
                  both_reaches=count(all_ok(correctness,{1,2,3})),arm_matches=count(match[True]),
                  arm_differs=count(match[False]),matching_to_different=flow(match[True],match[False]))
    need(moves['both_correct']==sum(changed.values()),'bad pair accounting')
    return result,correctness,changed


def score(reset_ids, choices):
    """Choices are trusted organizer parses keyed by (access, reset, reach, event, intent)."""
    need(len(reset_ids)==len(set(reset_ids))>0 and all(type(i) is int for i in reset_ids),'reset drift')
    keys = set(product(ACCESS,reset_ids,(0,1),EVENTS,(0,1)))
    need(type(choices) is dict and choices.keys()==keys and all(
        all(type(n) is int for n in (i,h,j)) and v in (None,*TOOLS)
        for (_,i,h,_,j),v in choices.items()),'missing, duplicated or unknown question')
    panels = [_panel({k[1:]:v for k,v in choices.items() if k[0]==a}) for a in ACCESS]
    out = {a:p[0] for a,p in zip(ACCESS,panels,strict=True)}
    out['visual_to_sensor'] = {name:flow(panels[0][j],panels[1][j])
                               for j,name in enumerate(('questions','changed_pairs'),1)}
    return out
