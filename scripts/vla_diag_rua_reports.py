"""Check a fresh stateless worker with both images and unreliable detector text."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-185-rua-tray-report-reliance'
sys.path.insert(0,str(HERE))
import combined185 as combined
from combined185 import joint, panel, tree
from exam181 import cli


def display(report):
    print('Supplied holds | 222 baseline and 432 reported questions; no new physical episodes')
    t = report['reports']['transfer']
    for mode in (*panel.CONDITIONS,*panel.PROJECTED):
        m = t['scores'][mode]
        print(mode,'| correct',tree.fmt(m['correct']),'| invalid',m['invalid'],'| both requests',
              tree.fmt(m['both_requests']),'| both orders',tree.fmt(m['both_orders']),
              '| complete pairs',tree.fmt(m['complete_pairs']))
    d = t['contrasts']['correct_to_incorrect']
    print('Reversing the report | changed among legal',tree.fmt(d['changed']),
          '| both correct',d['both_correct'],'| gained',d['gained'],'| lost',d['lost'])


def routing(doc):
    # Report the alternative where the host itself uses the predicted names.
    # Project from the same answer sheet; never charge another 222 requests.
    result = cli.score(doc,joint())
    sys.path.insert(0,str(HERE.parent/'codex-184-rua-tray-action-routing'))
    import rule184
    before = {k:doc['answers'][k] for k in combined.held.session.keys('all')}
    source = dict(version=combined.held.panel.VERSION,roster=combined.held.PIN,answers=before)
    report = rule184.score(source)
    combined.need(report['transfer']['rgb']['overall']['worker']['correct']==
                  result['reports']['transfer']['scores']['original']['correct'],'inconsistent action counts')
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='op',required=True)
    sub.add_parser('self-check')
    for op in ('score','decompose'):
        p = sub.add_parser(op)
        p.add_argument('answers',type=Path)
        p.add_argument('out',type=Path)
    for mode in ('run','verify'):
        q = sub.add_parser(mode)
        q.add_argument('packets',type=Path)
        q.add_argument('out',type=Path)
        if mode=='run':
            q.add_argument('--timeout',type=float,default=300)
            q.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    args = ap.parse_args()
    session = joint()
    if args.op=='self-check':
        for word in ('A','INVALID'):
            print('Constant control:',word)
            display(combined.score(dict.fromkeys(session.keys('all'),word)))
    elif args.op=='decompose':
        result = routing(tree.load_submission(args.answers))
        tree.save(args.out,result)
        import rule184
        rule184.display(result)
    elif args.op=='score':
        result = cli.score(tree.load_submission(args.answers),session)
        tree.save(args.out,result)
        display(result)
    elif args.op=='run':
        display(cli.run(args.packets,args.out,args.worker,args.timeout,session))
    else:
        display(cli.verify(args.packets,args.out,session))


if __name__=='__main__':
    main()
