"""Inspect held-package identity separately from acting on a visual condition."""
import argparse
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parents[1]/'experiments/shared/codex-168-rua-held-object'
sys.path.insert(0,str(HERE))
import exam168 as x
from exam168 import panel, session, tree
import vla_diag_rua_intent_format as cli


def control(word,active=session):
    return dict(version=active.panel.VERSION,roster=active.pin,answers=dict.fromkeys(active.keys('all'),word))


def display(report):
    panels=report['splits'].copy()
    if 'transfer' in report:
        panels['transfer (pooled, not additional)']=report['transfer']
    for split,r in panels.items():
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
    ap.add_argument('--tray',action='store_true',help='kitchen/study; one packet directory instead of ZIP + main packets')
    sub=ap.add_subparsers(dest='op',required=True)
    sub.add_parser('self-check')
    for op in ('run','verify','score','decompose'):
        q=sub.add_parser(op)
        if op in ('score','decompose'):
            q.add_argument('answers',type=Path)
        else:
            q.add_argument('images',type=Path,nargs='+',help='living ZIP and main packets, or tray packet directory')
        q.add_argument('out',type=Path)
        if op=='run':
            q.add_argument('--timeout',type=float,default=300)
            q.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a=ap.parse_args()
    active=session
    if a.tray:
        sys.path.insert(0,str(HERE.parent/'codex-181-rua-tray-held-object'))
        import exam181
        active=exam181.session
    if a.op=='self-check':
        for answer in ('A','INVALID'):
            print('Constant control:',answer)
            display(cli.score(control(answer,active),active))
        return
    if a.op=='decompose':
        if a.tray:
            sys.path.insert(0,str(HERE.parent/'codex-184-rua-tray-action-routing'))
            import rule184 as rule
        else:
            sys.path.insert(0,str(HERE.parent/'codex-170-rua-name-to-action'))
            import rule170 as rule
        report=rule.score(tree.load_submission(a.answers))
        tree.save(a.out,report)
        rule.display(report)
        return
    if a.op=='score':
        report=cli.score(tree.load_submission(a.answers),active)
        tree.save(a.out,report)
    else:
        if len(a.images)!=(1 if a.tray else 2):
            ap.error('expected a tray directory with --tray, otherwise living ZIP and main packet directory')
        archive=a.images[0] if a.tray else tuple(a.images)
        if a.op=='run':
            report=cli.run(archive,a.out,a.worker,a.timeout,active)
        else:
            report=cli.verify(archive,a.out,active)
    display(report)


if __name__=='__main__':
    main()
