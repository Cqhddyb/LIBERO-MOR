"""RUA hand-back: distinguish user intent from slot and answer-format preference."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-164-rua-intent-format'
sys.path.insert(0,str(HERE))
import exam164 as exam
from exam164 import p, tree, need, encode, skill


def transcript(rows):
    exam.validate_rows(rows,'all')
    return dict(version=p.VERSION,roster=exam.PIN,answers={r['question']:r['answer'] for r in rows})


def score(doc):
    need(type(doc) is dict and set(doc)=={'version','roster','answers'} and
         doc['version']==p.VERSION and doc['roster']==exam.PIN,'wrong panel or roster')
    return p.score(doc['answers'])


def control(kind):
    """An action preference and a listing preference are distinct negative controls."""
    need(kind in ('first','direct','delegate','abstain'),'unknown control')
    answers={}
    for k,r in p.frozen()[0]['inputs'].items():
        action=r['first'] if kind=='first' else kind
        if kind=='abstain':
            answers[k]='INVALID'
        elif r['mode']=='name':
            answers[k]=p.NAMES[action]
        else:
            answers[k]='AB'[p.order(r['first']).index(action)]
    return dict(version=p.VERSION,roster=exam.PIN,answers=answers)


def run(archive,out,argv,timeout=300):
    need(argv and not out.exists(),'use a fresh output path and a trusted worker')
    out.mkdir(parents=True)
    rows=exam.dispatch(archive,out/'receipts',argv,timeout=timeout)
    doc=transcript(rows)
    report=score(doc)
    tree.save(out/'answers.json',doc)
    tree.save(out/'card.json',report)
    return report


def verify(archive,out):
    need({v.name for v in out.iterdir()}=={'receipts','answers.json','card.json'},'incomplete or extra output')
    images=tree.read_images(exam.e.bank(),archive)
    rows=exam.read_rows(out/'receipts','all',images)
    doc=transcript(rows)
    result=score(doc)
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


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='mode',required=True)
    sub.add_parser('self-check')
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
    if a.mode=='self-check':
        for kind in ('first','direct','delegate','abstain'):
            print(kind,end=' | ')
            display(score(control(kind)))
    elif a.mode=='run':
        display(run(a.archive,a.out,a.worker,a.timeout))
    elif a.mode=='score':
        report=score(tree.load_submission(a.answers))
        tree.save(a.out,report)
        display(report)
    else:
        display(verify(a.archive,a.out))


if __name__=='__main__':
    main()
