"""Recount AT09n/o/r plus the unique decision and cost ledger, without model or simulator access."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_atlas_experience_card as history
from vla_diag_atlas_experience_card import ROOT, encode, need, sha, frac
import mask_feedback as ablation
from mask_feedback import n, pg

VERSION='AT09p-practice-card-v1'
MASK='faaf2e68669ea715b69741863e601b0a9253b4d90128f0382930517759e847cf'
LABELS={'none':'No note (reused)', 'same_order':'Same original order',
        'opposite_order':'Opposite original order', 'masked':'Same order, results masked'}


def verified(name,pin,fn):
    raw=(ROOT/name).read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==pin,'different source: '+name)
    doc=json.loads(raw)
    need(encode(fn(doc['check'],doc['rows']))+b'\n'==raw,'altered source: '+name)
    return doc


def ledger(old,new,practice):
    keys=[r['key'] for r in old+new]
    need(len(keys)==len(set(keys))==128,'cell duplicated or missing')
    seen=set()
    def count(entries):
        tokens=0
        for r in entries:
            q=r['reply']['query']
            need(q not in seen,'repeated inference')
            seen.add(q)
            tokens+=r['reply']['tokens']
        return dict(calls=len(entries),tokens=tokens)
    previous=count([v for row in old for v in (row['route'],row['declaration']) if v and not v['reused']])
    added=count([v['request'] for row in new for v in (row['route'],row['declaration']) if v])
    study=count([a['request'] for row in practice for a in row['attempts']])
    return dict(exam_cells=len(keys),previous=previous,new=added,practice=study,
                exam={k:previous[k]+added[k] for k in previous})


def build():
    original=history.build()
    pgdoc=verified('rua_practice.json',n.PRACTICE,pg.report)
    labeled=verified('note_exam.json',ablation.SOURCE,n.report)
    masked=verified('mask_feedback.json',MASK,ablation.report)
    need(all(v['check']['info']==original['profile'] for v in (pgdoc,labeled,masked)),'model profile changed')
    old=history.read('experience_exam.json')['rows']+history.read('explicit_update.json')['rows']
    costs=ledger(old,labeled['rows']+masked['rows'],pgdoc['rows'])
    need(costs['previous']==dict(calls=original['exam_calls'],tokens=original['output_tokens']),'old usage')
    for k in ('calls','tokens'):
        need(costs['new'][k]==sum(doc['summary']['usage'][k] for doc in (labeled,masked)) and
             costs['practice'][k]==pgdoc['summary'][k],'usage mismatch')
    reads=sum(doc['summary']['usage']['reads'] for doc in (labeled,masked))
    need(reads==costs['new']['calls'],'unverified use')
    arms={**labeled['summary']['arms'],'masked':masked['summary']['masked']}
    need(arms['none']['all']['correct']==original['panels']['none']['all']['correct'],'inconsistent comparator')
    by_arm=dict(none=n.prior.schedule()[1],same_order=labeled['rows'][::2],
                opposite_order=labeled['rows'][1::2],masked=masked['rows'])
    for arm,r in arms.items():
        need(r['keep']['n']==r['swap']['n']==8 and r['all']['n']==16,'arm coverage')
        rows=by_arm[arm]
        choices=[(v['route']['request'] if arm!='none' else v['route'])['reply']['choice'] for v in rows]
        r['swap_to_basket']=sum(c=='BASKET' for c in choices[1::4])
        r['swap_to_plate']=sum(c=='PLATE' for c in choices[3::4])
        need(r['swap_to_basket']+r['swap_to_plate']==r['swap']['correct'],'wrong direction attribution')
    practice=pgdoc['summary']
    retried=[r['attempts'] for r in pgdoc['rows'] if len(r['attempts'])==2]
    repeated=sum(a['request']['reply']['choice']==b['request']['reply']['choice'] for a,b in retried)
    return dict(protocol=VERSION,agent=original['agent'],profile=original['profile'],practice=practice,
                repeated=repeated,notes=pgdoc['frozen'],reads=reads,arms=arms,usage=costs,
                mask_vs_labeled=masked['summary']['vs_labeled'],exam_paths=original['physical_paths'],
                practice_paths=practice['physical_paths_reused'],new_physical_trials=0,
                sources={**history.PINS,'practice_views.json':pg.VIEWS,'rua_practice.json':n.PRACTICE,
                         'note_exam.json':ablation.SOURCE,'mask_feedback.json':MASK})


def markdown(doc):
    p=doc['practice']
    ch=doc['mask_vs_labeled']
    lines=['# RUA | Did the agent use its practice history?', '',
           f"{doc['agent']}, CPU BF16. Two packages, two possible allocations. The user can keep the order or swap the destinations after pickup.",'',
           '## Practice on one layout','',
           f"First attempt: **{p['first_pass']}/{p['cases']}**. After one retry per failure: **{p['final_pass']}/{p['cases']}**. "
           f"The agent repeated the prior answer on {frac(doc['repeated'],p['retries'])} retries. "
           f"Both notes retain failed attempts. Practice cost: {p['calls']} model calls, {p['tokens']} output tokens, "
           f"{p['equivalent_ticks']:,} equivalent control steps (budget {p['max_ticks']:,}).",'',
           '## Frozen notes on four other layouts','',
           '| History | Keep | Swap | Swap to basket | Swap to plate | Both updates right | Changed routes vs no note | Correct & DONE | False DONE / wrong |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for a,label in LABELS.items():
        c=doc['arms'][a]
        v=c['all']
        wrong=v['n']-v['correct']-v['invalid']
        lines.append(f"| {label} | {c['keep']['correct']}/8 | {c['swap']['correct']}/8 | {c['swap_to_basket']}/4 | "
                     f"{c['swap_to_plate']}/4 | {c['both_updates']}/8 | {c['vs_none']['changed_choice']}/16 | "
                     f"{v['done_correct']}/16 | {frac(v['false_done'],wrong)} |")
    cost=doc['usage']
    lines+=['','Direction refers to the pudding; the cheese goes to the other receiver. Each original order gets the same note on KEEP and SWAP. The opposite-order arm is not prerequisite-task transfer.','',
            f"Masking only PASS/FAIL changed **{ch['changed_route']}/16 routes** ({ch['gained']} gains, {ch['lost']} losses) and "
            f"**{ch['changed_declaration']}/16 declarations**. Attempt counts remain visible. A change confined to one direction is not evidence of a general swap rule.",'',
            f"All {doc['reads']} new requests bind the note, prompt and actual image pair. This establishes delivery, not causal use. "
            f"The [previous five conditions](experience_card.md) and the three added here contain **{cost['exam_cells']} distinct exam cells**, "
            f"{cost['exam']['calls']} model calls and {cost['exam']['tokens']} output tokens in total. The no-note row is counted once.",'',
            f"These are replay decisions on {doc['exam_paths']} verified exam paths and {doc['practice_paths']} separate practice paths, not new physical runs, independent tasks or an official ASPIRE evaluation. "
            'Keep [online results](rua_card.md) separate. [Evidence and pins](practice_card.json) · [Protocol](RUA.md).','',
            'Recount: `python scripts/vla_diag_atlas_practice_card.py --check`.']
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--json',action='store_true')
    args=parser.parse_args()
    doc=build()
    data,text=encode(doc)+b'\n',markdown(doc).encode()
    if args.check:
        for ext,blob in [('json',data),('md',text)]:
            need((ROOT/('practice_card.'+ext)).read_bytes().replace(b'\r\n',b'\n')==blob,'card changed: '+ext)
        print('Verified',doc['usage'],sha(data))
    else:sys.stdout.buffer.write(data if args.json else text)
