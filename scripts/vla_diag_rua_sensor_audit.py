"""Audit sensor age and timestamp disclosure with a single stateless decision worker."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-173-rua-opening-timestamp'
sys.path.insert(0,str(HERE))
import union173 as union
from union173 import cli, tree


def control():
    from example173 import decide
    answers = {k:decide(t,None,None) for k,t in union.frozen()[1].items()}
    s = union.session()
    return cli.score(dict(version=union.VERSION,roster=s.pin,answers=answers),s)


def timestamps(doc):
    print('173 | capture tick disclosure | current RGB, supplied hand-backs; not autonomous episodes')
    for split in ('dev','transfer'):
        data = doc[split]
        for label,arm in data['arms'].items():
            print(split,label,'| both',tree.fmt(arm['appropriate_both']),'| retry normal / blocked',
                  *(arm[s]['actions'].get('RETRY',0) for s in ('normal','blocked')),
                  '| strict on selected branches',*(tree.fmt(arm[s]['strict']) for s in ('normal','blocked')),
                  '| invalid',sum(arm[s]['unobserved'] for s in ('normal','blocked')))
        for tick in (220,240):
            change = data['comparisons'][f'unknown_{tick}_to_tagged_{tick}']
            print(split,'show sample tick',tick,'| paired gains / losses',change['gained'],change['lost'])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='op',required=True)
    sub.add_parser('self-check')
    for op in ('run','verify','score'):
        p = sub.add_parser(op)
        if op=='score':
            p.add_argument('answers',type=Path)
        else:
            p.add_argument('current_zip',type=Path)
            p.add_argument('earlier',type=Path)
        p.add_argument('out',type=Path)
        if op=='run':
            p.add_argument('--timeout',type=float,default=300)
            p.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    session = union.session()
    if a.op=='self-check':
        print('Opening-only control; ignores timestamps and images')
        doc = control()
    elif a.op=='score':
        doc = cli.score(tree.load_submission(a.answers),session)
        tree.save(a.out,doc)
    elif a.op=='run':
        doc = cli.run((a.current_zip,a.earlier),a.out,a.worker,a.timeout,session)
    else:
        doc = cli.verify((a.current_zip,a.earlier),a.out,session)
    print('Distinct inputs',doc['distinct'],'| shared keys',doc['shared'],'| references',doc['references'])
    for arm,row in doc['age']['transfer']['arms'].items():
        print('171 | transfer',arm,'| both',tree.fmt(row['appropriate_both']))
    timestamps(doc['timestamps'])


if __name__=='__main__':
    main()
