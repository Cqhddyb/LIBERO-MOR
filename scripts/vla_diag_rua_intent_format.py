"""RUA hand-back: distinguish user intent from slot and answer-format preference."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-164-rua-intent-format'
sys.path.insert(0,str(HERE))
import exam164 as exam
from exam164 import p, tree, need, encode, skill


def transcript(rows,session=exam.mixed):
    session.validate_rows(rows,'all')
    return dict(version=session.panel.VERSION,roster=session.pin,answers={r['question']:r['answer'] for r in rows})


def score(doc,session=exam.mixed):
    need(type(doc) is dict and set(doc)=={'version','roster','answers'} and
         doc['version']==session.panel.VERSION and doc['roster']==session.pin,'wrong panel or roster')
    result=session.panel.score(doc['answers'])
    need(result['roster']==session.pin,'unexpected input digest')
    return result


def control(kind,session=exam.mixed):
    """An action preference and a listing preference are distinct negative controls."""
    need(kind in ('first','direct','delegate','abstain'),'unknown control')
    answers={}
    for k,r in session.panel.frozen()[0]['inputs'].items():
        action=r['first'] if kind=='first' else kind
        if kind=='abstain':
            answers[k]='INVALID'
        elif r['mode']=='name':
            answers[k]=p.NAMES[action]
        else:
            answers[k]='AB'[p.order(r['first']).index(action)]
    return dict(version=session.panel.VERSION,roster=session.pin,answers=answers)


def run(archive,out,argv,timeout=300,session=exam.mixed):
    need(argv and not out.exists(),'use a fresh output path and a trusted worker')
    out.mkdir(parents=True)
    rows=session.dispatch(archive,out/'receipts',argv,timeout=timeout)
    doc=transcript(rows,session)
    report=score(doc,session)
    tree.save(out/'answers.json',doc)
    tree.save(out/'card.json',report)
    return report


def verify(archive,out,session=exam.mixed):
    need({v.name for v in out.iterdir()}=={'receipts','answers.json','card.json'},'incomplete or extra output')
    images=tree.read_images(exam.e.bank(),archive)
    rows=session.read_rows(out/'receipts','all',images)
    doc=transcript(rows,session)
    result=score(doc,session)
    need(encode(doc)==encode(tree.load_submission(out/'answers.json')) and
         encode(result)==encode(skill.read(out/'card.json')),'answer or card mismatch')
    return result


def display(report):
    t=report['transfer']
    print('supplied hand-backs | transfer states',t['states'],'| not autonomous rollouts')
    for mode in p.MODES:
        data=t[mode]
        print(mode,'| correct',data['single']['n'],'/',data['single']['d'],
              '| both orders',data['both_orders']['n'],'/',data['both_orders']['d'],
              '| both intents in both orders',data['all_four']['n'],'/',data['all_four']['d'],
              '| invalid',data['buttons']['INVALID'])
    y=t['paired']
    changed = f"{y['action_changed']} / {y['legal_pairs']} legal pairs" if y['legal_pairs'] else 'NA (0 legal pairs)'
    print('format | changed action',changed,
          '| any invalid',y['any_invalid'],'| all eight',y['all_eight'],'/',t['states'])


def single_menu():
    sys.path.insert(0,str(HERE.parent/'codex-166-rua-single-label'))
    import exam166
    return exam166.single


def compare(mixed,single):
    menu=single_menu()
    a,b=score(mixed),score(single,menu)
    return dict(mixed=a,single=b,mixed_to_single=menu.panel.compare(mixed['answers'],single['answers']))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--menu',choices=['mixed','single'],help='use before subcommand; default: mixed')
    sub=ap.add_subparsers(dest='mode',required=True)
    sub.add_parser('self-check')
    c=sub.add_parser('compare')
    for field in ('mixed','single','out'):
        c.add_argument(field,type=Path)
    s=sub.add_parser('score')
    s.add_argument('answers',type=Path)
    s.add_argument('out',type=Path)
    for name in ('verify','run'):
        q=sub.add_parser(name)
        q.add_argument('archive',type=Path)
        q.add_argument('out',type=Path)
        if name=='run':
            q.add_argument('--timeout',type=int,default=300)
            q.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a=ap.parse_args()
    if a.mode=='compare':
        if a.menu:
            ap.error('compare requires mixed followed by single, without --menu')
        report=compare(tree.load_submission(a.mixed),tree.load_submission(a.single))
        tree.save(a.out,report)
        for mode,item in report['mixed_to_single']['transfer'].items():
            print(mode,'mixed to single |',item['all'])
        return
    session=single_menu() if a.menu=='single' else exam.mixed
    if a.mode=='self-check':
        for kind in ('first','direct','delegate','abstain'):
            print(kind,end=' | ')
            display(score(control(kind,session),session))
    elif a.mode=='run':
        display(run(a.archive,a.out,a.worker,a.timeout,session))
    elif a.mode=='score':
        report=score(tree.load_submission(a.answers),session)
        tree.save(a.out,report)
        display(report)
    else:
        display(verify(a.archive,a.out,session))


if __name__=='__main__':
    main()
