"""Recount the two matched workers and a deliberately uncritical text-only control."""
import argparse
import gzip
import json
from pathlib import Path

import combined185 as combined
from combined185 import x, held, need, panel, encode, sha, tree
import example185

PILOT = 'ab66f3a90fcae34f2a19b268d9f2db4bed6ab3ac00275da0eadaf45fd3729504'
REST = '96dbc264b924892f63f7cb9b51fc338ca56aaf2e51282fa001cbb1fe3996956d'
JOINT = 'f237712d14f02536b45c75f9f4aab700862c481bfc5bbda60e2ac686794ba8e1'
TRUST = '3d35a2def001628deed519304853cefaf3947c4025cbf75613d84e878b875073'


def load():
    first = x.skill.read(panel.HERE/'pilot.json')
    raw = gzip.decompress((panel.HERE/'rest.json.gz').read_bytes())
    rest = json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(rest)+b'\n'==raw and sha(encode(rest))==REST and x.pilots(first)==PILOT,'changed receipts')
    return first,rest


def control():
    need(combined.joint().pin==JOINT,'different combined roster')
    answers = {k:example185.decide(t) for k,t in combined.frozen()[1].items()}
    result = combined.score(answers)
    need(sha(encode(result)+b'\n')==TRUST,'unexpected text-only score')
    return result


def check(packets=None,export=None):
    control()
    if packets is not None:
        x.source.check(packets)
    a,b = load()
    doc = x.build(a,b,x.session.images(packets) if packets else None)
    need(encode(doc)==encode(x.skill.read(panel.HERE/'card.json')),'changed report card')
    transcripts = {}
    for m in x.MODELS:
        new = held.cli.transcript(a[m]['rows']+b[m]['rows'],x.session)['answers']
        transcripts[m] = combined.combine(x.reference()[m][1],new)
        scores = held.cli.score(transcripts[m],combined.joint())['reports']
        need(encode(scores)==encode({k:doc['results'][m][k] for k in scores}),'different combined scores')
    if export is not None:
        export.mkdir()
        for m,transcript in transcripts.items():
            tree.save(export/(m+'.json'),transcript)
    return doc


def display(doc):
    for m,row in doc['results'].items():
        scores = row['transfer']['scores']
        swap = row['transfer']['contrasts']['correct_to_incorrect']
        print('185 |',m,'| original / unavailable / correct / incorrect',
              *(tree.fmt(scores[k]['correct']) for k in ('original',*panel.CONDITIONS)),
              '| changed among legal',tree.fmt(swap['changed']),'| both correct',swap['both_correct'],
              '| supplied decisions, not rollouts')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--packets',type=Path)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    display(check(args.packets,args.export))
