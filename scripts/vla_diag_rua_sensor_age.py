"""Measure how camera and gripper age change recovery choices after a skill returns."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-171-rua-handoff-freshness'
sys.path.insert(0, str(HERE))
from exam171 import PIN, cli, panel, session, tree


def control():
    # Image-blind negative control from the process worker, not a general controller.
    sys.path.insert(0, str(HERE.parent/'codex-167-rua-process-card'))
    from example167 import decide
    answers = {k:decide(t,None,None) for k,t in panel.frozen()[1].items()}
    return cli.score(dict(version=panel.VERSION, roster=PIN, answers=answers),session)


def display(r):
    print('171 |',r['distinct'],'different inputs for',r['references'],
          'references; supplied hand-backs only, no new episodes')
    for split in ('dev','transfer'):
        for label,arm in r[split]['arms'].items():
            print(split,label,'| both choices',tree.fmt(arm['appropriate_both']),
                  '| same input',arm['identical_pairs'],'| normal / blocked retries',
                  *(arm[s]['actions'].get('RETRY',0) for s in ('normal','blocked')),
                  '| strict on known selected branches',
                  *(tree.fmt(arm[s]['strict']) for s in ('normal','blocked')),
                  '| invalid',sum(arm[s]['unobserved'] for s in ('normal','blocked')))
        for name,delta in r[split]['comparisons'].items():
            print(split,name,'| different answers / changed inputs',delta['answers_changed'],'/',
                  delta['visible_changed'],'| pairs gained / lost', delta['gained'],'/',delta['lost'])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='op',required=True)
    sub.add_parser('self-check')
    for op in ('run','verify','score'):
        parser = sub.add_parser(op)
        if op == 'score':
            parser.add_argument('answers',type=Path)
        else:
            parser.add_argument('current_zip',type=Path)
            parser.add_argument('earlier',type=Path)
        parser.add_argument('out',type=Path)
        if op == 'run':
            parser.add_argument('--timeout',type=float,default=300)
            parser.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    if a.op == 'self-check':
        print('Control using only the stated gripper opening')
        result = control()
    elif a.op == 'score':
        result = cli.score(tree.load_submission(a.answers),session)
        tree.save(a.out,result)
    elif a.op == 'run':
        result = cli.run((a.current_zip,a.earlier),a.out,a.worker,a.timeout,session)
    else:
        result = cli.verify((a.current_zip,a.earlier),a.out,session)
    display(result)


if __name__ == '__main__':
    main()
