"""Use an unmodified 290 peer with entirely new constant-image synthetic prompts."""
import argparse
import json
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-290-rua-feedback-guard'))
import exam290 as prior
from exam290 import read,pin,sha,dump,require,e,PEERS,SOURCES,reference
import tools283 as adapter
import vla_diag_rua_feedback_controls as controls


def protocol():
    return dict(schema='post-hoc-synthetic-control-v1',peers=PEERS,previous=pin(prior.protocol()),
                scripts={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in (Path(__file__),Path(controls.__file__))})


def plan():
    questions,_ = controls.design()
    for item in questions:
        packet = e.prior.worker.wire(item['text'],e.prior.host.GRAY*2)
        key,text,_ = e.prior.worker.unpack(packet)
        require(key==item['key'] and text==item['text'] and packet==e.prior.host.materialize(item,[]),'bad control')
    return dict(phase='dev',protocol=pin(protocol()),roster=pin(questions),requests=questions)


def verify(peer,doc,spec):
    require(spec==plan() and peer in PEERS and doc['plan']==pin(spec) and doc['phase']=='dev' and
            doc['protocol']==spec['protocol'] and set(doc)=={'protocol','phase','plan','gate','calls','host'},
            'unmatched controls')
    prior.gate(peer,doc['gate'],reference(peer))
    replies = {}
    for q,c,r in zip(spec['requests'],doc['calls'],doc['host'],strict=True):
        key = q['key']
        e.prior.host.call(c,key,q['text'],e.prior.host.materialize(q,[]))
        require(key not in replies and r==dict(question=key,packet=c['packet'],answer=pin(c),wait_ns=r['wait_ns']) and
                type(r['wait_ns']) is int and r['wait_ns']>=c['local_ns'],'missing or invalid receipt')
        replies[key] = c['letter']
    return replies


def matched():
    spec = plan()
    logs = {p:read(HERE/(p+'.json.gz')) for p in PEERS}
    replies = {p:verify(p,doc,spec) for p,doc in logs.items()}
    for calls in zip(*(doc['calls'] for doc in logs.values()),strict=True):
        e.align(*calls)
    return spec,logs,replies


def recount(log,card):
    """Recover the target by parsing actual text, independent of the answer key."""
    from collections import Counter
    choices = Counter()
    matrix = Counter()
    for item,c in zip(plan()['requests'],log['calls'],strict=True):
        lines = item['text'].splitlines()
        check = lines[4].split('blank images. ')[1]
        if check.startswith('Output the letter'):
            mode,letter = 'letter',check[-2]
        else:
            if check.startswith('Select this operation'):
                mode = 'action'
                hint = {'Proceed':'Continue','Flag':'wrong container','Report':'neither','Request':'Ask for'}[
                        check.split(': ')[1].split()[0]]
            else:
                mode = 'state'
                desired = lines[3].split(' in the ')[1].split(' and the ')[0]
                hint = ('Ask for' if 'unknown' in check else 'neither' if 'outside both' in check else
                        'Continue' if ('inside the '+desired+'.') in check else 'wrong container')
            letter, = [s[0] for s in lines[5:9] if hint in s]
        v = c['logits']
        respond = 'ABCD'[v.index(max(v))] if v.count(max(v))==1 else 'INVALID'
        matrix[mode,letter,respond] += 1
        choices[mode] += int(letter==respond)
    for mode,table in card.items():
        require(choices[mode]==table['correct'] and all(matrix[mode,k,v]==n for k,cols in table['matrix'].items()
                for v,n in cols.items()),'different target or response')


def audit():
    spec,logs,replies = matched()
    out = dict(protocol=pin(protocol()),plan=pin(spec),benchmark_episodes=0)
    for p,doc in logs.items():
        card = controls.score(replies[p])
        recount(doc,card)
        out[p] = dict(receipts=pin(doc),levels=card)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action',required=True)
    sub.add_parser('verify')
    run = sub.add_parser('run')
    run.add_argument('participant')
    run.add_argument('out',type=Path)
    run.add_argument('argv',nargs=argparse.REMAINDER)
    grade = sub.add_parser('grade')
    grade.add_argument('participant')
    grade.add_argument('file',type=Path)
    grade.add_argument('seal')
    args = p.parse_args()
    spec = plan()
    if args.action=='verify':
        doc = audit()
        require(pin(doc)==pin(read(HERE/'card.json')),'control results changed')
        print(dump(doc).decode())
    elif args.action=='run':
        print(adapter.run(spec,args.participant,{},args.out,args.argv,180))
    else:
        doc = json.loads(args.file.read_bytes(),object_pairs_hook=adapter.strict_object)
        require(pin(doc)==args.seal,'wrong seal')
        answers = adapter.check_receipt(spec,args.participant,doc)
        print(dump(controls.score(answers)).decode())


if __name__=='__main__':
    main()
