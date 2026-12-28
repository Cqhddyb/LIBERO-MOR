"""Bind only the question packets and supervisor replies. No continuation results."""
import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

import infer232 as endpoint
import actions200 as prior
from actions200 import exam, encode, need, read, save, sha

HERE = Path(__file__).resolve().parent
PARTS = ('pilot', 'rest')


def schedule():
    old, qs = exam.frozen()
    worker = endpoint.profile()
    need(all(old['worker'][k] == worker[k] for k in worker if k not in ('sources','model','torch'))
         and old['worker']['model'] != worker['model'], 'worker or interface changed')
    need(len(old['pilot']) == 9 and len(old['rest']) == 168 and
         len(set(old['pilot'] + old['rest'])) == len(qs) == 177, 'different question set')
    return dict(schema='conditioned-delegation-v1', protocol=sha(encode(old)),
                packets=sha(encode(exam.packet_pins())), worker=worker,
                pilot=old['pilot'], rest=old['rest']), qs


@lru_cache(None)
def frozen():
    doc, qs = schedule()
    need(encode(doc) == encode(read(HERE / 'plan.json')), 'changed plan')
    return doc, qs


def packets(archive):
    pins = exam.verify_packets(archive)
    images = exam.images(archive)
    for k, question in frozen()[1].items():
        raw = exam.api.api.payload(question, images)[:-1]
        need(endpoint.unpack(raw)[:3] == (2, k, question['text']) and sha(raw) == pins[k],
             'different 2B worker input')
    return pins


def verify(part, doc):
    spec, qs = frozen()
    need(part in PARTS and set(doc) == {'roster','part','gate','rows','calls'} and
         doc['part'] == part and doc['roster'] == sha(encode(spec)) and
         len(doc['rows']) == len(doc['calls']) == len(spec[part]), 'partial or wrong ledger')
    gate = doc['gate']
    need(set(gate) == {'checks','profile'} and encode(gate['profile']) == encode(spec['worker'])
         and len(gate['checks']) == 2, 'unexpected worker')
    raw = endpoint.worker.synthetic()
    stage, k, txt, _ = endpoint.unpack(raw)
    for c in gate['checks']:
        need(c['answer'] in (*endpoint.worker.WORDS[stage], 'INVALID') and type(c['stage']) is int,
             'unknown synthetic response')
        exam.source.call_fields(c, k, stage, txt, sha(raw), c['answer'])
    a, b = [{k:v for k,v in c.items() if k != 'local_ns'} for c in gate['checks']]
    need(a == b, 'unstable process')
    for k, r, c in zip(spec[part], doc['rows'], doc['calls'], strict=True):
        need(set(r) == {'answer','question','wait_ns','packet'} and r['question'] == k and
             r['packet'] == exam.packet_pins()[k] and r['answer'] in (*exam.api.WORDS,'INVALID') and
             type(r['wait_ns']) is int and r['wait_ns'] > 0 and type(c['stage']) is int,
             'unbound response')
        exam.source.call_fields(c, k, 2, qs[k]['text'], r['packet'], r['answer'])
    return sha(encode(a))


def seal(path, part, archive):
    spec, _ = frozen()
    pins = packets(archive)
    rows = read(path / 'answers.json')
    need(not (path / 'pending.json').exists() and len(list(path.glob('*.sent'))) == len(spec[part]),
         'open exchange')
    for i, r in enumerate(rows):
        need(read(path / f'{i:03d}.sent') == dict(question=r['question'], packet=pins[r['question']])
             and read(path / f'{i:03d}.json') == r, 'exchange mismatch')
    calls = [json.loads(line) for line in (path / 'calls.jsonl').read_bytes().splitlines()]
    doc = dict(roster=sha(encode(spec)), part=part, gate=read(path / 'gate.json'), calls=calls, rows=rows)
    verify(part, doc)
    return doc


def decisions(first, rest):
    gate = verify('pilot', first)
    need(gate == verify('rest', rest), 'synthetic response changed')
    rows = first['rows'] + rest['rows']
    manifest = prior.roster()
    _, questions, _ = prior.api.register(manifest, three_way=True)
    need(questions == frozen()[1], 'panel mismatch')
    actions = prior.api.tally(manifest, rows, exam.packet_pins(), three_way=True)
    return dict(gate=gate, pilot=sha(encode(first)), rest=sha(encode(rest)), new_physical_runs=0,
                worker_ns=sum(c['local_ns'] for c in first['calls'] + rest['calls']), actions=actions)


def check(write=False):
    first = read(HERE / 'pilot.json')
    raw = gzip.decompress((HERE / 'rest.json.gz').read_bytes())
    rest = json.loads(raw)
    need(raw == encode(rest) + b'\n', 'noncanonical receipt')
    doc = decisions(first, rest)
    if write:
        save(HERE / 'actions.json', doc)
    need(encode(doc) == encode(read(HERE / 'actions.json')), 'changed supervisor card')
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--freeze', action='store_true')
    mode.add_argument('--pilot', action='store_true')
    mode.add_argument('--answers', action='store_true')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    need(not args.write or args.answers, 'only the complete decision ledger may be saved')
    if args.freeze:
        save(HERE / 'plan.json', schedule()[0])
    spec, qs = frozen()
    print('plan', sha(encode(spec)), len(qs), 'packets', spec['packets'])
    if args.archive:
        packets(args.archive)
        print('private inputs matched')
    if args.pilot:
        doc = read(HERE / 'pilot.json')
        print('pilot', sha(encode(doc)), 'gate', verify('pilot', doc))
    if args.answers:
        doc = check(args.write)
        print('actions', sha(encode(doc)), 'worker_ns', doc['worker_ns'])
        a = doc['actions']
        print('232 | 2B conditional decisions only | questions', a['questions'], 'gray', a['unique_gray'],
              'invalid', a['invalid'], 'stable', a['stable'], 'changed', a['changed_by_rotation'])
        for name, row in sorted(a['by_menu'].items()):
            print(name, encode(row).decode())
