"""Host-side parity test on sealed, outcome-selected historical questions. Not a new trial."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-235-rua-tool-order-balance'))
import actions235 as source
from actions235 import pin, need, encode, read, save, test, PARTS
import vla_diag_rua_unselected as api


@lru_cache(None)
def prior():
    sealed = source.check('2b')
    before, rows = source.old('2b')
    spec, extra, pins = test.frozen()
    path = source.previous.HERE
    calls = read(path/'pilot.json')['calls'] + json.loads(gzip.decompress((path/'rest.json.gz').read_bytes()))['calls']
    for part in PARTS:
        doc, gate = test.load('2b',part)
        need(gate==before['gate'], 'changed worker')
        rows.extend(doc['rows'])
        calls.extend(doc['calls'])
    questions = test.exam.frozen()[1] | extra
    wires = test.exam.packet_pins() | pins
    need(len(rows)==len(questions)==len(wires)==354, 'historical input count')
    old = source.previous.prior.roster()
    visible = [dict((k,r[k]) for k in ('motion','instruction','horizon','rgb')) for pair in old['pairs'] for r in pair]
    manifest = dict(schema=api.panel.UNLABELLED,returns=visible)
    need(api.register(manifest)[1]==questions, 'different visible fields')
    card = api.tally(manifest,wires,rows)
    actions = sealed['actions']
    need(card['observed']==actions['real'] and card['gray']==actions['gray'] and
         all(card['decisions'][m]==actions['decisions'][m] for m in api.NAMES),'decision parity')
    for row,call in zip(rows,calls,strict=True):
        need(all(row[k]==call[k] for k in ('question','answer','packet')) and
             type(call['local_ns']) is int and 0<call['local_ns']<=row['wait_ns'],'historical call not bound')
    return dict(calls={c['question']:c for c in calls},model=spec['workers']['2b'],gate=before['gate'],evidence=pin(sealed),questions=questions,
                answers={r['question']:r for r in rows},packets=wires)


if __name__=='__main__':
    doc = prior()
    print('prior input and decision parity',len(doc['answers']),doc['evidence'],doc['gate'])
