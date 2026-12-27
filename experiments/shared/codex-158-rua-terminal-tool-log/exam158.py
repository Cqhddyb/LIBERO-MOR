"""Issue only distinct non-privileged terminal questions. Cross-check the model's separate receipts."""
from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter_ns

import freeze158 as f
from freeze158 import checked, e, encode, need, observer, sha, skill, tree

PIN = '0b097464dc86802041bc9b6ec8d83f07ae05fb7a521818321b908063700b8b95'


def keys(part):
    spec = checked()
    need(part in ('pilot','rest') and sha(encode(spec)+b'\n') == PIN, 'unregistered session')
    return spec[part]


def verify(part, doc, images=None):
    roster = keys(part)
    need(set(doc) == {'roster','part','gate','calls','receipts'} and doc['roster'] == PIN and doc['part'] == part
         and len(doc['calls']) == len(doc['receipts']) == len(roster), 'incomplete session')
    gate = observer.x.gate('8b', doc['gate'])
    for key, call, receipt in zip(roster, doc['calls'], doc['receipts'], strict=True):
        e.check_call(call, 3, key, checked()['inputs'][key]['prompt'], receipt['packet'])
        need(receipt == dict(question=key, answer=call['answer'], packet=call['packet'], wait_ns=receipt['wait_ns'])
             and type(receipt['wait_ns']) is int and receipt['wait_ns'] >= call['local_ns'], 'bad host receipt')
        if images is not None:
            need(sha(f.packet(key, images)[:-1]) == receipt['packet'], 'incorrect actual pixels')
    return gate


def run(out, archive, part, argv, pilot=None):
    images = tree.read_images(e.bank(), archive)
    if part == 'rest':
        need(pilot and skill.raw(f.HERE/'pilot.json') == (out/'pilot.json').read_bytes(), 'missing pilot')
        verify('pilot', skill.read(out/'pilot.json', pilot), images)
    else:
        need(pilot is None, 'unexpected release pin')
    roster = keys(part)
    for key in roster:
        f.packet(key, images)
    folder = out/part
    folder.mkdir(parents=True)
    receipts = []
    with tree.worker(argv, 300) as exchange:
        for i, key in enumerate(roster):
            line = f.packet(key, images)
            lock = folder/'pending.json'
            tree.save(lock, dict(question=key))
            start = perf_counter_ns()
            response = exchange(line)
            wait = perf_counter_ns()-start
            word = tree.parse_reply(response, key)
            need(word in ('DONE', 'FAILED', 'INVALID'), 'invalid response packet')
            receipt = dict(question=key, answer=word, packet=sha(line[:-1]), wait_ns=wait)
            tree.save(folder/f'{i:03d}.json', receipt)
            receipts.append(receipt)
            lock.rename(folder/f'{i:03d}.sent')
            if (i+1) % 20 == 0:
                print('8b', i+1, '/', len(roster), flush=True)
    tree.save(folder/'finished', sha(encode(receipts)))


def seal(out, archive, part):
    root = out/part
    roster = keys(part)
    need(not (root/'pending.json').exists() and len(list(root.glob('*.sent'))) == len(roster) ==
         len(list(root.glob('[0-9]*.json'))), 'unresolved dispatch')
    receipts = []
    for i, key in enumerate(roster):
        need(skill.read(root/f'{i:03d}.sent') == dict(question=key), 'dispatch mismatch')
        receipts.append(skill.read(root/f'{i:03d}.json'))
    need(skill.read(root/'finished') == sha(encode(receipts)), 'unverified session end')
    log = (root/'calls.jsonl').read_bytes()
    calls = [json.loads(x, object_pairs_hook=tree.strict_object) for x in log.splitlines()]
    need(log == b''.join(encode(x)+b'\n' for x in calls), 'noncanonical worker log')
    doc = dict(roster=PIN, part=part, gate=skill.read(root/'gate.json'), calls=calls, receipts=receipts)
    gate = verify(part, doc, tree.read_images(e.bank(), archive))
    if part == 'rest':
        need(gate == verify('pilot', skill.read(f.HERE/'pilot.json')), 'model probe drift')
    tree.save(out/(part+'.json'), doc)
    print(part, len(calls), sha(encode(doc)+b'\n'), gate)
