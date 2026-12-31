"""Isolated image service enrollment and raw reply projection, no remote transport."""
from pathlib import Path
import argparse
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
S = HERE.parent
PREV = S/'codex-385-rua-schema-constrained'
WIRE = S/'codex-379-rua-midreach-visual-tools'
BASE = S/'codex-369-rua-alignment-authority'
SEQ = S/'codex-389-atlas-ordered-alignment'
sys.path[:0] = list(map(str,(HERE,PREV,WIRE,BASE,SEQ)))
import wire379 as wire
import grammar393 as grammar
import brain369 as medium
from read389 import pin, need, encode as enc, sha, valid, read, save

SNAPSHOT = '9106e0b6e0c9fe5a02ecc0fd0fc644b61649f77e672cdfe50426aef19b9c652d'
NAMES = ('brain393.py','grammar393.py','grammar385.py','wire379.py','brain369.py','policy369.py')
LIMIT = 120_000_000_000


def package():
    snapshot = read(S/'codex-283-rua-visual-tool-binding'/'snapshot.json')
    need(pin(snapshot) == SNAPSHOT and snapshot['repo'] == 'Qwen/Qwen3-VL-2B-Instruct', 'model snapshot drift')
    files = {name:(d/name).read_bytes().replace(b'\r\n',b'\n')
             for name,d in zip(NAMES,(HERE,HERE,PREV,WIRE,BASE,BASE),strict=True)}
    src = files['brain369.py']
    need(src.count(medium.MODEL.encode()) == 1, 'ambiguous checkpoint declaration')
    files['brain369.py'] = src.replace(medium.MODEL.encode(),SNAPSHOT.encode()).replace(b'exact 8B',b'exact 2B')
    files['snapshot.json'] = enc(snapshot)+b'\n'
    return files


def protocol():
    return dict(version='ordered-tools-v1', stack=medium.STACK, snapshot=SNAPSHOT, cap=wire.CAP,
                worker={k:sha(v) for k,v in package().items()}, host=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
                limit_ns=LIMIT, dtype='bfloat16', processor='cpu', threads=8, sample=False, beams=1)


def lock():
    p = protocol()
    need(enc(p) == enc(read(HERE/'protocol.json')), 'peer protocol drift')
    return pin(p)


def generation(row,prompt,images,field):
    need(set(row) == {'prompt','images','input_tokens','generated','text','length'} and
         valid(row['input_tokens']) and type(row['length']) is int and 0 < row['length'] < 4096 and
         row['prompt'] == sha(prompt.encode()) and row['images'] == images and type(row['generated']) is list and
         0 < len(row['generated']) <= wire.CAP and all(type(t) is int and 0 <= t < 200000 for t in row['generated']),
         'invalid generation record')
    value = grammar.decision(row['text'],field)
    need(value is not None,'not a permitted JSON reply')
    return value


def qualify(doc):
    p = protocol()
    checks = doc['checks']
    need(len(checks) == 8 and enc(checks[:4]) == enc(checks[4:]) and enc(doc) == enc(dict(
         protocol=p['version'], checks=checks, stack=p['stack'], snapshot=SNAPSHOT, cap=wire.CAP,
         code=[p['worker'][k] for k in NAMES])), 'worker version, number of checks or determinism')
    for r,(text,frames,k,v) in zip(checks,grammar.checks()*2,strict=True):
        need(generation(r,text,[sha(f) for f in frames],k) == v,'semantic fixture failed')
    need(len({pin(x['generated']) for x in checks}) == 4, 'merged token sequences')
    return pin(doc)


def gate():
    lock()
    return qualify(read(HERE/'gate.json'))


def check_turn(turn,prompt,images,field,fixtures):
    keys = ('packet','header','input_tokens','output_tokens','response')
    need(set(turn) == {*keys,'ns','wait_ns','generated','length','value'} and all(valid(turn[k]) for k in keys)
         and turn['header'] == sha(wire.header(prompt,images)) and
         all(type(turn[k]) is int for k in ('ns','wait_ns','generated','length')) and
         0 < turn['ns'] <= turn['wait_ns'] < LIMIT and 0 < turn['length'] < 4096, 'unmatched call or clocks')
    k = 2 if field == 'first' else 3
    v = turn['value']
    label = enc({field:v})
    need(len(images) == k and grammar.decision(label.decode(),field) is not None and turn['response'] == sha(label),
         'wrong task type, value or decoded response')
    token_ids, = [r['generated'] for r in fixtures['checks'][:4] if r['text'] == label.decode()]
    need(turn['generated'] == len(token_ids) and turn['output_tokens'] == pin(token_ids), 'wrong generated tokens')
    return v


def project(reply,prompt,frames,field,wait_ns,fixtures):
    raw = dict(reply)
    packet = wire.packet(prompt,frames)
    images = [sha(f) for f in frames]
    need(raw.pop('packet') == sha(packet), 'wrong input bytes')
    ns = raw.pop('ns')
    v = generation(raw,prompt,images,field)
    turn = dict(packet=sha(packet), header=sha(wire.header(prompt,images)), value=v, ns=ns, wait_ns=wait_ns,
                input_tokens=raw['input_tokens'], length=raw['length'], output_tokens=pin(raw['generated']),
                generated=len(raw['generated']), response=sha(raw['text'].encode()))
    check_turn(turn,prompt,images,field,fixtures)
    return turn


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--freeze',action='store_true')
    cli.add_argument('--gate',action='store_true')
    args = cli.parse_args()
    if args.freeze:
        save(HERE/'protocol.json',protocol())
    print('protocol',lock())
    if args.gate:
        print('gate',gate())
