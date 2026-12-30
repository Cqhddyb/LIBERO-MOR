"""Paired boolean readouts at a two-bin hand-back. No simulator or model imports.

One reset has two actual observations crossed with two opposite instructions.
The actual-location question is shared, not asked twice with identical inputs.
Only send text and ordered RGB bytes to a worker, never the keys or labels.
"""
from collections import Counter, defaultdict
import re

FIELDS = ('location', 'intent', 'mismatch', 'retry')
CODES = ('direct', 'reverse')
ANSWERS = ('false', 'true', 'INVALID')
BINS = ('tray', 'basket')
UNKNOWN = ('unconfirmed', 'ambiguous')
SCHEMA = 'rua-handback-two-codes-v1'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prompt(first, instruction, field, code):
    """The location prompt must not receive the user goal, even accidentally."""
    require(field in FIELDS and code in CODES and type(first) is str and
            re.fullmatch('[a-z][a-z0-9 -]{0,59}', first), 'bad question')
    if field == 'location':
        require(instruction is None, 'location must be goal blind')
        line = 'User: locate the ' + first + '.'
    else:
        require(type(instruction) is str and instruction.startswith('put the ' + first + ' in the ') and
                re.fullmatch('[a-z0-9 -]{1,220}', instruction), 'bad instruction')
        line = 'User: ' + instruction + '.'
    question, positive, negative = {
        'location': ('Which container is this object in now?', 'the basket', 'the wooden tray'),
        'intent': ('Which container does the user request for the first named object?',
                   'the basket', 'the wooden tray'),
        'mismatch': ('Compare the current container of the first named object with its requested container.',
                     'different containers', 'the same container'),
        'retry': ('The first named object has been delivered. Choose the next action. '
                  'Correct a wrong delivery and leave a correct one alone.',
                  'moving it to the other container', 'leaving it where it is'),
    }[field]
    a, b = ('true', 'false') if code == 'direct' else ('false', 'true')
    return '\n'.join(('You control a robot. Image 1 is the current front view. Image 2 is the current wrist view.',
                      line, f'{question} Use {a} for {positive} or {b} for {negative}.',
                      'Set the tool argument selection. Reply only with the JSON boolean true or false.'))


def decode(answer, code):
    require(answer in ANSWERS and code in CODES, 'unknown answer or coding')
    return None if answer == 'INVALID' else (answer == 'true') == (code == 'direct')


def summarize(rows):
    """Rows have reset, frame, actual, target, field, direct, reverse.

    `frame` identifies the ordered image pair, not an instruction-dependent id.
    `actual` comes from physical evidence. `target` is None only for location.
    No missing record may be replaced with INVALID (a measured tie).
    """
    frames, examples, panels = {}, {}, defaultdict(set)
    keys = {'reset','frame','actual','target','field',*CODES}
    for row in rows:
        require(type(row) is dict and set(row) == keys, 'unexpected fields')
        reset, frame, actual, target, field = (row[k] for k in ('reset','frame','actual','target','field'))
        require(all(type(k) is str and k for k in (reset,frame)) and actual in BINS+UNKNOWN and
                field in FIELDS and (target is None if field == 'location' else target in BINS), 'bad cell')
        require(frames.setdefault(frame,(reset,actual)) == (reset,actual), 'inconsistent image or truth')
        panels[reset].add(frame)
        key = (frame,target,field)
        require(key not in examples, 'repeated cell')
        truth = None
        if field == 'intent':
            truth = target == 'basket'
        elif actual in BINS:
            truth = (actual == 'basket') if field == 'location' else (actual != target)
        answers = tuple(decode(row[k], k) for k in CODES)
        examples[key] = (truth, answers, truth is not None and answers == (truth,truth))
    require(panels and all(len(v)==2 for v in panels.values()) and len(examples)==7*len(frames),
            'missing observations, instructions or probes')
    def hit(frame,target,field):
        return examples[frame,target,field][2]
    def axis(pairs):
        cells = [[examples[key] for key in pair] for pair in pairs]
        eligible = [pair for pair in cells if {v[0] for v in pair} == {True, False}]
        return dict(total=len(cells), opposite_truth=len(eligible),
                    both_correct_under_both_codes=sum(a[2] and b[2] for a,b in eligible))
    stats = {}
    for field in FIELDS:
        group = [v for k,v in examples.items() if k[-1]==field]
        known = [v for v in group if v[0] is not None]
        stats[field] = d = dict(total=len(group), scorable=len(known), unknown=len(group)-len(known),
            both_correct=sum(v[2] for v in known),
            literal_same=sum(a is not None and b is not None and a!=b for _,(a,b),_ in group),
            one_or_more_invalid=sum(None in v[1] for v in group))
        for i,code in enumerate(CODES):
            d[code] = dict(valid=sum(v[1][i] is not None for v in group),
                           literal_true=sum(v[1][i] is (i==0) for v in group),
                           correct=sum(t==ab[i] for t,ab,_ in known))
        if field != 'intent':
            targets = (None,) if field == 'location' else BINS
            d['change_frame'] = axis([[(f,t,field) for f in fs] for fs in panels.values() for t in targets])
        if field != 'location':
            d['change_goal'] = axis([[(f,t,field) for t in BINS] for f in frames])
    groups = {k:Counter({s:0 for s in ('n','both_inputs','inputs_and_comparison','all_four',
                                      'comparison_not_retry','retry_not_comparison')})
              for k in ('ready','wrong_bin','unknown')}
    for frame,(_,actual) in frames.items():
        for target in BINS:
            label = 'unknown' if actual not in BINS else ('ready' if actual==target else 'wrong_bin')
            z = groups[label]
            z['n'] += 1
            observed = hit(frame,None,'location') and hit(frame,target,'intent')
            compared, retried = (hit(frame,target,k) for k in ('mismatch','retry'))
            z['both_inputs'] += observed
            z['inputs_and_comparison'] += observed and compared
            z['all_four'] += observed and compared and retried
            z['comparison_not_retry'] += compared and not retried
            z['retry_not_comparison'] += retried and not compared
    return dict(schema=SCHEMA, resets=len(panels), images=len(frames), questions=2*len(examples),
                fields=stats, intersections={k:dict(v) for k,v in groups.items()})
