"""Compare a worker's conditional choices to a host rule on its own naming replies.

No policy calls. The rule receives decoded reports and a requested name, never
an answer key. The physical branch table is used only to grade the choices.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
import vla_diag_rua_held as held
from vla_diag_rua_held import panel as p, session, tree
from panel168 import encode, fraction, need, sha

VERSION = 'rua-name-to-action-v1'
GROUPS = ('right', 'wrong', 'conflict', 'invalid')
MODES = ('worker', 'consensus', 'first', 'second')


def decode(word, task, reverse):
    if word == 'INVALID':
        return None
    need(word in ('A', 'B'), 'expected a canonical button')
    return p.order(task, reverse)['AB'.index(word)]


def route(prediction, request):
    need(prediction in (None, *p.OBJECTS) and request in p.OBJECTS, 'unknown name')
    if prediction is None:
        return None
    return 'direct' if prediction == request else 'delegate'


def decide(refs, answers):
    def pair(task):
        return tuple(decode(answers[k], task, rev) for k, rev in
                     zip(refs[task], (False, True), strict=True))
    a, b = pair('identify')
    agree = a if a == b else None
    choices = []
    for target in p.OBJECTS:
        for actual in pair(target):
            choices.append((actual, route(agree, target), route(a, target), route(b, target)))
    return (a, b), choices


def grade(row, names, choices):
    if None in names:
        group = 'invalid'
    elif names[0] != names[1]:
        group = 'conflict'
    else:
        group = 'right' if names[0] == row['item'] else 'wrong'
    keys = [p.expected(row, target) for target in p.OBJECTS for _ in range(2)]
    need(sorted(keys) == ['delegate']*2 + ['direct']*2, 'not an opposite-action pair')
    # Four characters: first requested package in both menu orders, then second.
    def status(prediction, key):
        return '-' if prediction is None else ('+' if prediction == key else 'x')
    marks = {mode: ''.join(status(a, k) for a, k in zip(preds, keys, strict=True))
             for mode, preds in zip(MODES, zip(*choices, strict=True), strict=True)}
    return dict(key=row['key'], layout=row['layout'], group=group,
                intent=''.join('R' if k == 'direct' else 'K' for k in keys), **marks)


def counts(marks):
    n = len(marks)
    correct = marks.count('+')
    valid = n - marks.count('-')
    return dict(correct=fraction(correct, n), coverage=fraction(valid, n), wrong=marks.count('x'),
                unanswered=n-valid, correct_if_answered=fraction(correct, valid))


def changes(before, after):
    cells = [(a == '+', b == '+') for a, b in zip(before, after, strict=True)]
    return dict(both=cells.count((True, True)), gained=cells.count((False, True)),
                lost=cells.count((True, False)), neither=cells.count((False, False)),
                lost_to_abstention=sum(a == '+' and b == '-' for a, b in zip(before, after, strict=True)))


def summary(records, pairs):
    def measure(mode):
        marks = ''.join(r[mode] for r in records)
        complete = sum(all(records[i][mode] == '++++' for i in pair) for pair in pairs)
        report = dict(**counts(marks), full_pairs=fraction(complete, len(pairs)))
        if mode != 'worker':
            report['vs_worker'] = changes(''.join(r['worker'] for r in records), marks)
        return report
    return {mode: measure(mode) for mode in MODES}


def strata(records):
    def subset(group):
        rows = [r for r in records if r['group'] == group]
        def action(intent):
            return counts(''.join(mark for r in rows for mark, kind in
                                  zip(r['worker'], r['intent'], strict=True) if kind == intent))
        return dict(states=len(rows), release=action('R'), keep=action('K'),
                    worker=counts(''.join(r['worker'] for r in rows)),
                    all_four=fraction(sum(r['worker'] == '++++' for r in rows), len(rows)))
    return {group: subset(group) for group in GROUPS}


def panel(rows, answers, blank_refs, reference):
    records = [grade(r, *decide(blank_refs or r['refs'], answers)) for r in rows]
    summary_all = summary(records, p.pairs(rows))
    groups = strata(records)
    need(summary_all['worker']['correct'] == reference['action']['correct'] and
         summary_all['worker']['full_pairs'] == reference['action']['complete_pairs'] and
         summary_all['worker']['unanswered'] == reference['action']['invalid'] and
         groups['right']['states'] == reference['identify']['both_orders']['n'] and
         summary_all['consensus']['full_pairs'] == reference['identify']['complete_pairs'] and
         summary_all['consensus']['correct']['n'] == 4*groups['right']['states'] and
         summary_all['consensus']['wrong'] == 4*groups['wrong']['states'] and
         summary_all['consensus']['unanswered'] == 4*(groups['conflict']['states']+groups['invalid']['states']),
         'disagreement with the original held-package score or the fixed rule')
    layouts = {}
    for layout in sorted({r['layout'] for r in rows}):
        ix = [i for i,r in enumerate(rows) if r['layout'] == layout]
        layouts[str(layout)] = summary([records[i] for i in ix], p.pairs([rows[i] for i in ix]))
    return dict(overall=summary_all, by_name=groups, layouts=layouts, cases=records)


def score(doc):
    base = held.cli.score(doc, session)
    spec = p.frozen()[0]
    result = {}
    for split in p.SPLITS:
        rows = [r for r in spec['rows'] if r['split'] == split]
        result[split] = {view: panel(rows, doc['answers'], refs, base['splits'][split][view])
                         for view, refs in [('rgb', None), ('gray', spec['gray'])]}
    return dict(version=VERSION, roster=session.pin, transcript=sha(encode(doc)),
                original_questions=base['questions'], new_calls=0, new_episodes=0, splits=result)


def display(report):
    print('170 | same-worker naming projection; no new calls or physical episodes')
    for split, views in report['splits'].items():
        part = views['rgb']
        stats = part['overall']
        names = part['by_name']['right']
        print(split, '| stable right states', names['states'], 'worker there', tree.fmt(names['worker']['correct']),
              '| all worker', tree.fmt(stats['worker']['correct']))
        for mode in MODES[1:]:
            m = stats[mode]
            delta = m['vs_worker']
            print(' ', mode, tree.fmt(m['correct']), '| coverage', tree.fmt(m['coverage']),
                  '| gained / lost', delta['gained'], '/', delta['lost'], '| lost to abstention',
                  delta['lost_to_abstention'], '| full pairs', tree.fmt(m['full_pairs']),
                  '| gray', tree.fmt(views['gray']['overall'][mode]['correct']))
