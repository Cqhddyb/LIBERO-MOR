"""AT09l. Recount path choice and completion judgment on the frozen two-skill tree."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]/'experiments/shared/codex-031-atlas'
sys.path.insert(0,str(ROOT))
import explicit_update as contrast
from experience_exam import BANK, bank, report as experience
from bank_audit import encode, need, sha

VERSION = 'AT09l-experience-scorecard-v1'
WORDING = 'acc6ff5dfb05abe06e0bff0af2b53fa31afcb0ca9f301f2ca961f3082bccc54e'
LABELS = {'none':'No demonstration', 'direct':'One dual demonstration',
          'prerequisites':'Two single demonstrations','pudding_first':'Explicit: pudding first',
          'cheese_first':'Explicit: cream cheese first'}
PINS = {'jaw_controls.json':bank.visual.SOURCE, 'visual_composition.json':bank.PIN,
        'experience_bank.json':BANK,'experience_exam.json':contrast.SOURCE,'explicit_update.json':WORDING}


def read(name):
    b=(ROOT/name).read_bytes().replace(b'\r\n',b'\n')
    need(sha(b)==PINS[name],'unexpected receipt: '+name)
    return json.loads(b)


def panel(a,paired):
    # Do not turn failed declarations into bad route choices or count invalid routes as dispatched.
    out={}
    for k in ('all','keep','swap'):
        v=a[k]
        bad=v['invalid'] if 'invalid' in v else v['route_invalid']
        bad_decl=v['invalid_declaration'] if 'invalid_declaration' in v else v['declaration_invalid']
        need(v['n']==(16 if k=='all' else 8) and v['n']==v['correct']+v['wrong']+bad==v['plate']+v['basket']+bad
             and bad==v['no_declaration'] and v['correct']>=v['done_correct']+v['missed_done']
             and v['wrong']>=v['false_done']+v['failed_correct'] and v['n']==sum(v[b] for b in
             ('done_correct','false_done','missed_done','failed_correct'))+bad+bad_decl,'branch accounting')
        out[k]=dict(n=v['n'],correct=v['correct'],wrong=v['wrong'],invalid_route=bad,plate=v['plate'],
                    basket=v['basket'],true_done=v['done_correct'],false_done=v['false_done'],
                    missed_done=v['missed_done'],true_failed=v['failed_correct'],invalid_declaration=bad_decl)
    need(all(out['all'][k]==out['keep'][k]+out['swap'][k] for k in out['all']),'unpaired totals')
    n=out['all']['correct']
    need(max(0,n-8)<=paired<=min(out[k]['correct'] for k in ('keep','swap')),'impossible paired total')
    changes=a['vs_relative'] if 'vs_relative' in a else a['vs_none']
    need(sum(changes.values())==16 and n==changes['gain']+changes['both'],'pairing drift')
    return dict(**out,both_updates=paired,order_pairs=8,vs_no_demo=changes)


def build():
    # This also verifies the atomic skills, continuous composition and the paired input registry.
    sources={name:read(name) for name in PINS}
    views=sources['experience_bank.json']
    need(bank.report(views['rows'])==views,'view ledger')
    baseline=sources['experience_exam.json']
    update=sources['explicit_update.json']
    for doc,recount in ((baseline,experience),(update,contrast.report)):
        need(encode(recount(doc['check'],doc['rows']))==encode(doc),'decision ledger')
    arms=baseline['summary']['by_arm']
    panels={k:panel(arms[k],arms[k]['both_updates_correct']) for k in bank.ARMS}
    wording=update['summary']
    for k,v in wording['arms'].items():
        row=panel(v,v['paired_correct'])
        if k=='relative':
            need(row==panels['none'],'shared comparator differs')
        else:
            panels[k]=row
    need(set(panels)==set(LABELS),'arm coverage')
    rows=baseline['rows']+update['rows']
    need(len(rows)==len({r['key'] for r in rows})==sum(p['all']['n'] for p in panels.values())==80,'duplicated cells')
    calls=[r[k] for r in rows for k in ('route','declaration') if r[k] is not None and not r[k]['reused']]
    need(len(calls)==len({c['reply']['query'] for c in calls})==baseline['summary']['distinct_exam_calls']+
         wording['usage']['calls'],'inference ledger')
    info=baseline['check']['info']
    need(info==update['check']['info'],'different execution profiles')
    return dict(version=VERSION,scope='decision replay, related development starts, not native ASPIRE',
                agent='Qwen3-VL-2B-Instruct',profile=info,sources=PINS,panels=panels,
                order_agreement=dict(same_route=wording['same_valid_route'],both_invalid=wording['same_invalid'],
                                     pairs=wording['order_pairs']),
                decision_cells=len(rows),exam_calls=len(calls),output_tokens=sum(c['reply']['tokens'] for c in calls),
                physical_paths=views['summary']['branch_replays'],new_physical_trials=0,
                layouts=views['summary']['exam_starts'],practice_ticks={r['arm']:r['ticks'] for r in views['registry']['lessons']})


def frac(n,d):
    return f'{n}/{d}' if d else 'N/A'


def markdown(doc):
    lines=['# RUA decision card | two packages and a mid-task update','',
           f"{doc['agent']}, {doc['profile']['device']} BF16. {doc['layouts']} related layouts, two initial orders, "
           'two updates. Each comparison holds the visual branch and tool interface fixed.','',
           '## Route and completion report','',
           '| Condition | Keep | Swap | Both updates right | Wrong route | Invalid | False DONE / wrong | Missed DONE / correct | Gains / losses |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for k,title in LABELS.items():
        p=doc['panels'][k]
        a=p['all']
        ch=p['vs_no_demo']
        vals=[title,frac(p['keep']['correct'],p['keep']['n']),frac(p['swap']['correct'],p['swap']['n']),
              frac(p['both_updates'],p['order_pairs']),str(a['wrong']),str(a['invalid_route']),
              frac(a['false_done'],a['wrong']),frac(a['missed_done'],a['correct']),f"+{ch['gain']} / -{ch['loss']}"]
        lines.append('| '+' | '.join(vals)+' |')
    lines += ['', 'The first three rows use a relative update with different demonstrations. The last two have no '
              'demonstration and explicitly name both destinations. Gains and losses are paired against the first row. '
              'A pair is one original order in one layout, with both KEEP and SWAP answered correctly.','',
              '## What the agent does on SWAP','',
              '| Condition | Plate | Basket | Invalid route | True DONE | False DONE | Missed DONE | True FAILED | Invalid declaration |',
              '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for k,title in LABELS.items():
        s=doc['panels'][k]['swap']
        values=[str(s[n]) for n in ('plate','basket','invalid_route','true_done','false_done','missed_done','true_failed','invalid_declaration')]
        lines.append('| '+' | '.join([title,*values])+' |')
    agr=doc['order_agreement']
    lines += ['',f"Explicit order agreement: {frac(agr['same_route'],agr['pairs'])}. Plate/basket denotes the pudding destination; "
              'the other package goes to the other receiver. The two demonstrations use the same total control budget per '
              'order (560 ticks on a separate layout). They are supplied examples, not autonomous practice.','',
              f"{doc['decision_cells']} unique decision cells, {doc['exam_calls']} distinct model calls, {doc['output_tokens']} generated tokens "
              f"(exam only). {doc['physical_paths']} previously verified physical paths, no new physical trajectories. "
              'Do not pool with online agent episodes, native policy scores or real-time measurements. This is not ASPIRE.','',
              'Recount from the repository root: `python scripts/vla_diag_atlas_experience_card.py --check`. '
              'See [the protocols](RUA.md) and [the machine-readable card](experience_card.json) for source digests.']
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--json',action='store_true')
    ap.add_argument('--check',action='store_true')
    args=ap.parse_args()
    doc=build()
    data,text=encode(doc)+b'\n',markdown(doc).encode()
    if args.check:
        for suffix,raw in [('json',data),('md',text)]:
            need((ROOT/('experience_card.'+suffix)).read_bytes().replace(b'\r\n',b'\n')==raw,'changed card: '+suffix)
        print('Verified',doc['decision_cells'],'unique cells;',doc['exam_calls'],'calls;',sha(data))
    else:sys.stdout.buffer.write(data if args.json else text)
