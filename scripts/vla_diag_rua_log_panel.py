"""Run a stateless observer with crossed tool histories, or recount its answers without images."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'experiments/shared/codex-158-rua-terminal-tool-log')]
import exam158 as exam
from exam158 import f, need, tree
import vla_diag_rua_log_cross as cross
import vla_diag_rua_terminal as terminal

SCHEMA = 'tree40-terminal-tool-history-v1'


def roster():
    spec = f.checked()
    order = exam.keys('pilot') + exam.keys('rest')
    need(len(order) == len(set(order)) == 160 and set(order) == set(spec['inputs']), 'invalid roster')
    return spec


def transcript(answers):
    return dict(schema=SCHEMA, roster=exam.PIN, answers=answers)


def control(name):
    spec = roster()
    if name == 'match_only':
        # A deliberately blind observer: trust the displayed request pair, not the pixels.
        return transcript({k:'DONE' if a == 'MM' else 'FAILED'
                           for row in spec['rows'] for a,k in row['questions'].items()})
    need(name in terminal.OPTIONS, 'unknown control')
    return transcript(dict.fromkeys(spec['inputs'], name))


def summarize(pairs):
    """A condition can switch on one or both edges per axis. Never count it twice."""
    result = cross.score(pairs)
    result['field_switches'] = {}
    for axis, edges in cross.PAIRS.items():
        legal = [[(x[a], x[b]) for a,b in edges if 'INVALID' not in (x[a], x[b])] for _,x in pairs]
        result['field_switches'][axis] = dict(
            any_legal_edge=sum(bool(options) for options in legal),
            both_edges_legal=sum(len(options)==2 for options in legal),
            switched=sum(any(a!=b for a,b in options) for options in legal))
    return result


def score(doc):
    spec = roster()
    need(type(doc) is dict and set(doc) == {'schema','roster','answers'} and doc['schema'] == SCHEMA
         and doc['roster'] == exam.PIN, 'wrong terminal tool-log panel')
    answers = doc['answers']
    need(type(answers) is dict and set(answers) == set(spec['inputs']) and
         all(v in terminal.OPTIONS for v in answers.values()), 'missing or invalid declaration')
    report = dict(schema=SCHEMA, roster=exam.PIN, questions=len(answers), new_physical_trials=0)
    for name,dev in (('dev',True), ('transfer',False)):
        rows = [r for r in spec['rows'] if (r['layout']==0)==dev]
        pairs = [(r['strict'], {a:answers[k] for a,k in r['questions'].items()}) for r in rows]
        views = {tree.pixel_id(spec['inputs'][r['questions']['MM']]['rgb']) for r in rows}
        report[name] = dict(layouts=len({r['layout'] for r in rows}), distinct_views=len(views),
                            wrong_route=sum(r['actual']!=r['goal'] for r in rows),
                            positive=summarize([v for v in pairs if v[0]]),
                            negative=summarize([v for v in pairs if not v[0]]), **summarize(pairs))
    return report


def packet(spec,k,images):
    need(spec is f.checked(), 'unexpected question panel')
    return f.packet(k,images)


def run(archive,out,argv,timeout):
    return terminal.run_panel(roster(),packet,transcript,score,archive,out,argv,timeout)


def verify(out,archive):
    return terminal.verify_panel(roster(),packet,transcript,score,out,archive)


def display(report):
    t = report['transfer']
    print('transfer | conditions', t['conditions'], '| all correct', t['all_correct'],
          '| invariant', t['invariant'], '| invalid in any cell', t['any_invalid'],
          '| switches', {k:v['switched'] for k,v in t['field_switches'].items()})
    for arm,cell in t['by_display'].items():
        misses = cell['failed_if_positive']
        false = cell['done_if_negative']
        print(' ', arm, '| missed successes', misses['n'], '/', misses['d'],
              '| false DONE among negatives', false['n'], '/', false['d'],
              '| invalid', cell['invalid_positive']+cell['invalid_negative'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    modes.add_parser('self-check')
    read = modes.add_parser('score')
    read.add_argument('answers', type=Path)
    read.add_argument('out', type=Path)
    for name in ('run','verify'):
        cmd = modes.add_parser(name)
        cmd.add_argument('archive', type=Path)
        cmd.add_argument('out', type=Path)
        if name == 'run':
            cmd.add_argument('--timeout', type=int, default=300)
            cmd.add_argument('--worker', nargs=argparse.REMAINDER, required=True)
    a = parser.parse_args()
    if a.mode == 'self-check':
        for name in (*terminal.OPTIONS, 'match_only'):
            print(name, end=' | ')
            display(score(control(name)))
    elif a.mode == 'score':
        card = score(tree.load_submission(a.answers))
        tree.save(a.out, card)
        display(card)
    elif a.mode == 'verify':
        display(verify(a.out, a.archive))
    else:
        display(run(a.archive, a.out, a.worker, a.timeout))
