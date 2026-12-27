"""Inspect held-package identity separately from acting on a visual condition."""
import argparse
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parents[1]/'experiments/shared/codex-168-rua-held-object'
sys.path.insert(0,str(HERE))
import exam168 as x
from exam168 import panel, session, tree
import vla_diag_rua_intent_format as cli


def control(word):
    return dict(version=panel.VERSION,roster=x.PIN,answers=dict.fromkeys(session.keys('all'),word))


def display(report):
    for split,r in report['splits'].items():
        print(split,'states',r['states'],'complete pairs',r['pairs'],'joint',tree.fmt(r['rgb']['joint']))
        for kind in ('identify','action'):
            data=r['rgb'][kind]
            print(' ',kind,'correct',tree.fmt(data['correct']),'invalid',data['invalid'],
                  '| both images at same wording',tree.fmt(data['both_images']),
                  '| both orders',tree.fmt(data['both_orders']),'| full pairs',tree.fmt(data['complete_pairs']),
                  '| gray correct',tree.fmt(r['gray'][kind]['correct']),'| gray to RGB',r['gray_to_rgb'][kind])
        print('  both requests at same image and order',tree.fmt(r['rgb']['both_requests']))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='op',required=True)
    sub.add_parser('self-check')
    for op in ('run','verify','score','decompose'):
        q=sub.add_parser(op)
        if op in ('score','decompose'):
            q.add_argument('answers',type=Path)
        else:
            q.add_argument('living_zip',type=Path)
            q.add_argument('main_packets',type=Path)
        q.add_argument('out',type=Path)
        if op=='run':
            q.add_argument('--timeout',type=float,default=300)
            q.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a=ap.parse_args()
    if a.op=='self-check':
        for answer in ('A','INVALID'):
            print('Constant control:',answer)
            display(cli.score(control(answer),session))
        return
    if a.op=='decompose':
        sys.path.insert(0, str(HERE.parent/'codex-170-rua-name-to-action'))
        import rule170
        report=rule170.score(tree.load_submission(a.answers))
        tree.save(a.out,report)
        rule170.display(report)
        return
    if a.op=='score':
        report=cli.score(tree.load_submission(a.answers),session)
        tree.save(a.out,report)
    else:
        archive=(a.living_zip,a.main_packets)
        if a.op=='run':
            report=cli.run(archive,a.out,a.worker,a.timeout,session)
        else:
            report=cli.verify(archive,a.out,session)
    display(report)


if __name__=='__main__':
    main()
