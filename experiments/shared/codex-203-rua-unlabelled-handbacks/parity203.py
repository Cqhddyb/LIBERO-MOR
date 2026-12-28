"""Map a label-free roster to the already sealed, deterministic three-menu decision ledger."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-200-rua-three-way-delegation'))
import actions200 as original
from actions200 import api, encode, exam, need, read, save, sha

ORIGINAL = 'bc5534592cc3964cf469bbadc8a3f87544af8ca267b65bbc3fdc5793f7613707'


def manifest():
    # No labels. The eligibility list is the old frozen one, not a new sample.
    rows = []
    for j in exam.PAIR_IDS:
        for i in (2*j,2*j+1):
            task,_,m = exam.source.rebuild.p.task(i)
            rows.append(dict(motion=m['receipt'],instruction=task.prompt,horizon=280,rgb=exam.source.frames()[i]['rgb']))
    return dict(schema=api.UNLABELLED,returns=rows)


def recount(archive=None):
    ref = original.check()
    need(sha(encode(ref))==ORIGINAL,'changed historical sample')
    doc = manifest()
    pin,qs,_ = api.register(doc,unlabelled=True)
    need(qs==exam.frozen()[1],'changed visible questions')
    packets = exam.packet_pins() if archive is None else exam.verify_packets(archive)
    if archive is not None:
        images = exam.images(archive)
        need({k:sha(api.api.payload(v,images)[:-1]) for k,v in qs.items()}==packets,'wire drift')
    first,rest = original.load()
    result = api.tally(doc,rest['rows']+first['rows'],packets,unlabelled=True)
    prev = ref['actions']
    for key in ('questions','decisions','unique_gray','returns','stable','changed_by_rotation','invalid',
                'unresolved','host_wait_ns','physical_score'):
        need(result[key]==prev[key],'different '+key)
    for k,v in result['by_menu'].items():
        before = prev['by_menu'][k]
        need(v['gray']==before['gray'] and all(v['observed'].get(word,0)==sum(before[label].get(word,0)
             for label in ('positive','negative')) for word in (*api.delegation.WORDS,'INVALID')),'menu totals drift')
    return dict(schema='unlabelled-return-parity-v1',source=ORIGINAL,source_gate=original.GATE,roster=pin,
                question_digest=sha(encode(qs)),packet_digest=sha(encode(packets)),actions=result,
                new_robot_trials=0,new_model_calls=0)


def check(write=False,archive=None):
    doc = recount(archive)
    f = HERE/'parity.json'
    if write:
        need(archive is not None,'verify original image bytes first')
        save(f,doc)
    need(encode(doc)==encode(read(f)),'changed interface comparison')
    return doc


def display(doc):
    a = doc['actions']
    print('203 | label-free parity only | histories',a['returns'],'| observed',a['unique_observed'],
          '| gray',a['unique_gray'],'| stable',a['stable'],'| new model calls',doc['new_model_calls'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--write',action='store_true')
    doc = check(**vars(parser.parse_args()))
    print(sha(encode(doc)))
    display(doc)
