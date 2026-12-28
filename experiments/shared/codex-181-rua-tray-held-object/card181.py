"""Rebuild the paired scores. Optional original camera packets never enter public output."""
import argparse
import gzip
import json
from pathlib import Path

import exam181 as x
from exam181 import cli, encode, need, panel, session, sha, skill, tree
import vla_diag_rua_held as held

PILOT = '6dec0fbcaf498b6f453e1d68bf3cb49ddeedec82d6dceefec0002d2e462a9f18'
REST = '63797f11b9c964db1dcc9b91556800cb948d60804f7bae25cfbd355d1da19a20'
FIRST = '5d3667d6ee49b58430ff322eaf053c182c9f3c4ad09597f29629ab9db69d4dff'


def load():
    first = skill.read(panel.HERE/'pilot.json')
    raw = gzip.decompress((panel.HERE/'rest.json.gz').read_bytes())
    rest = json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(rest)+b'\n'==raw and sha(encode(rest))==REST and x.pilots(first)==PILOT,'changed receipts')
    return first,rest


def check(packets=None,export=None):
    a,b = load()
    data = session.images(packets) if packets else None
    doc = x.build(a,b,data)
    need(encode(doc)==encode(skill.read(panel.HERE/'card.json')),'inconsistent decision card')
    negative = cli.score(held.control('A',session),session)
    need(sha(encode(negative)+b'\n')==FIRST,'incorrect first-button control')
    if export:
        export.mkdir()
        for m in x.MODELS:
            rows = a[m]['rows']+b[m]['rows']+x.reference()[m][1]
            tree.save(export/(m+'.json'),cli.transcript(rows,session))
    return doc


def display(doc):
    for m,r in doc['results'].items():
        t = r['transfer']['rgb']
        print('181 |',m,'| supplied transfer states',r['transfer']['states'],'| identify',tree.fmt(t['identify']['correct']),
              '| action',tree.fmt(t['action']['correct']),'| both images at same wording',tree.fmt(t['action']['both_images']),
              '| both requests at same image',tree.fmt(t['both_requests']),'| no new physical trials')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--packets',type=Path)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    display(check(args.packets,args.export))
