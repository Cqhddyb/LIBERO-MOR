"""Run a trusted stateless JSONL router on private views, or recount the published example."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import exam283 as exam
from exam283 import dump,pin,sha,require,api
from vla_diag_rua_jsonl import save,worker,payload,parse_reply,strict_object


def image_key(pair):
    return sha(bytes.fromhex(''.join(pair)))


def expected(plan):
    return {image_key(j['images']):j['images'] for j in plan['requests'] if j['source'] is not None}


def load_images(plan,archive):
    result = {}
    pairs = expected(plan)
    with ZipFile(archive) as z:
        require(sorted(z.namelist())==sorted(pairs),'image inventory mismatch')
        for k,both in pairs.items():
            require(z.getinfo(k).file_size==2*api.SIZE,'wrong RGB length')
            raw = z.read(k)
            require([sha(raw[:api.SIZE]),sha(raw[api.SIZE:])]==both,'image bytes changed')
            result[k] = raw
    return result


def choose(roots,stimulus):
    if stimulus['source'] is None:
        raw = bytes([127])*2*api.SIZE
    else:
        raw = roots[image_key(stimulus['images'])]
    require([sha(raw[:api.SIZE]),sha(raw[api.SIZE:])]==stimulus['images'],'bad input')
    return payload(stimulus['text'],raw)


def binding(plan,participant):
    require(exam.host.valid(participant),'precommit a participant profile')
    return dict(schema='external-two-bin-router-v1',participant=participant,plan=pin(plan),part=plan['phase'])


def check_receipt(plan,participant,doc):
    require(type(doc.get('events')) is list and doc==dict(binding(plan,participant),events=doc['events']),
            'wrong identity, conditions or fields')
    answers = {}
    for item,event in zip(plan['requests'],doc['events'],strict=True):
        key = item['key']
        require(set(event)=={'question','answer','wait_ns'} and event['question']==key and key not in answers
                and type(event['wait_ns']) is int and event['wait_ns']>0 and
                event['answer'] in (*api.LETTERS,'INVALID'),'unscheduled response')
        answers[key] = event['answer']
    return answers


def run(plan,participant,images,out,argv,timeout):
    header = binding(plan,participant)
    require(argv and set(images)==set(expected(plan)),'worker and verified images required')
    out.mkdir()
    save(out/'registration.json',header)
    events = []
    with (out/'issued.jsonl').open('xb') as sent,(out/'returned.jsonl').open('xb') as received, \
            worker(argv,timeout) as ask:
        for q in plan['requests']:
            line = choose(images,q)
            sent.write(dump(dict(question=q['key'],packet=sha(line[:-1])))+b'\n')
            sent.flush()
            start = time.perf_counter_ns()
            reply = ask(line)
            elapsed = time.perf_counter_ns()-start
            letter = parse_reply(reply,q['key'])
            event = dict(question=q['key'],answer=letter if letter in api.LETTERS and len(letter)==1 else 'INVALID',
                         wait_ns=elapsed)
            received.write(dump(event)+b'\n')
            received.flush()
            events.append(event)
    doc = dict(header,events=events)
    check_receipt(plan,participant,doc)
    save(out/'answers.json',doc)
    return pin(doc)


def grade(plan,refs,participant,doc,seal):
    require(exam.host.valid(seal) and pin(doc)==seal,'wrong answer digest')
    answers = check_receipt(plan,participant,doc)
    return dict(part=plan['phase'],participant=participant,seal=seal,card=api.card(refs,answers),
                host_wait_ns=sum(x['wait_ns'] for x in doc['events']),checkpoint_authenticated=False)


def independent(refs,plan,log,card):
    """Count split-pair success directly from raw A-D logits without the score function."""
    raw = {}
    for call in log['calls']:
        v = call['logits']
        top = [i for i,x in enumerate(v) if x==max(v)]
        raw[call['question']] = top[0] if len(top)==1 else None
    require(len(raw)==len(plan['requests']),'missing score vector')
    for m,tools in [('forward',('pp','pr','rp','rr')),('reversed',('rr','rp','pr','pp'))]:
        for kind in ('real','gray'):
            correct = 0
            counts = {'shared':0,'split':0}
            for r in refs:
                require(r['order']==[1,-1],'unexpected physical side')
                goal = r['goal'][1::3]
                indices = []
                for pair in r['rgb']:
                    rgb = pair if kind=='real' else [sha(bytes([127])*api.SIZE)]*2
                    q = sha(sha256(api.text(r['instruction'],m).encode()).digest()+bytes.fromhex(''.join(rgb)))
                    indices.append(raw[q])
                hits = [i==tools.index(s) for i,s in zip(indices,[goal,goal[::-1]],strict=True)]
                correct += sum(hits)
                counts['shared' if goal[0]==goal[1] else 'split'] += all(hits)
            summary = card['menus'][m][kind]
            require(correct==summary['selected_correct'] and all(summary['by_goal'][k]['both']==n
                    for k,n in counts.items()),'logit recount disagrees')


def verify():
    example = exam.evaluate()
    require(pin(example)==pin(exam.read(HERE/'card.json')),'original counts changed')
    for part,(plan,refs) in exam.panels().items():
        log = exam.read(HERE/(part+'.json.gz'))
        require(pin(log)==example[part]['receipts'],'wrong archived answers')
        independent(refs,plan,log,example[part]['card'])
    return example


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest='action',required=True)
    subs.add_parser('verify')
    for act in ('images','run','grade'):
        q = subs.add_parser(act)
        q.add_argument('part',choices=('dev','transfer'))
        if act!='images':
            q.add_argument('participant')
        if act=='run':
            q.add_argument('archive',type=Path)
            q.add_argument('out',type=Path)
            q.add_argument('argv',nargs=argparse.REMAINDER)
        if act=='grade':
            q.add_argument('file',type=Path)
            q.add_argument('seal')
    a = p.parse_args()
    if a.action=='verify':
        print(dump(verify()).decode())
    else:
        spec,refs = exam.panels()[a.part]
        if a.action=='images':
            print(dump(expected(spec)).decode())
        elif a.action=='run':
            print(run(spec,a.participant,load_images(spec,a.archive),a.out,a.argv,180))
        else:
            doc = json.loads(a.file.read_bytes(),object_pairs_hook=strict_object)
            print(dump(grade(spec,refs,a.participant,doc,a.seal)).decode())
