"""Evaluate independently supplied Boolean answers on the 32 matched handbacks.

The evaluator holds all image bytes, identifies the questions and authenticates the participant.
This module accepts a complete data-only ledger, never executable participant code.
"""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import probe461 as probe
from probe461 import HERE, CELLS, canonical, digest, read, need, sha, peer
from vla_diag_rua_recovery_menu import parse

PLAN = '34aa6d2571aa7477c31a69aabd1bedb923e329262ffdcc842a49b510af9200fc'
RELEASE = '180df72c9822c460dd2f90b854c9c7879ae61114fe7ace4f317d36b8d260708c'
REPORT = 'e8f49042b49fcd4ed226bf95d168259c11cf515164f30a92da564b307ce38315'


def prompts(points,jobs):
    """Rebuild the complete set without sending archived 8B responses to another model.

    The caller joins its authorized RGBs against images, sends ONLY text and the three
    RGBs in order, and records each reply under the matching header *outside* the model.
    """
    by_header = {j['header']:j for j in jobs}
    result = {}
    for point in points:
        images = by_header[point['mapping']['F+']]['images']
        idx = int(point['pair'].split('-')[1])
        task = probe.live.h.pairs.reference.generate(idx,point['side'])[0]
        need(task['request']==point['request'],'different instruction')
        q = dict(instruction=task['instruction'],observation=dict(dx_um=point['dx_um']))
        for cell,k in point['mapping'].items():
            text = probe.question(q,cell)
            need(k not in result and sha(peer.wire.header(text,images))==k,'wrong observation or question')
            result[k] = dict(text=text,images=images)
    need(len(result)==128,'incomplete question set')
    return {k:result[k] for k in sorted(result,key=lambda k:digest(['new-participant-v1',k]))}


def submission(path,actor,seal):
    need(peer.src.valid(actor) and peer.src.valid(seal) and path.is_file(),'require actor and answer commitment')
    with path.open('rb') as f:
        raw = f.read(65537)
    need(len(raw)<=65536,'oversized answer ledger')
    try:
        doc = parse(raw)
    except RecursionError as exc:
        raise ValueError('excessive nesting') from exc
    need(type(doc) is dict and set(doc)=={'plan','actor','answers'} and doc['plan']==PLAN and
         doc['actor']==actor and type(doc['answers']) is dict and len(doc['answers'])==128 and
         all(peer.src.valid(k) and type(v) is bool for k,v in doc['answers'].items()) and digest(doc)==seal,
         'wrong design, identity, answer type, count or commitment')
    return doc['answers']


def external(points,answers):
    # Each participant must answer *all four* statements. No fall back to the historical
    # Boolean, even when its question was first measured in an in-loop control run.
    keys = {k for p in points for k in p['mapping'].values()}
    need(set(answers)==keys and len(keys)==4*len(points) and all(type(v) is bool for v in answers.values()),
         'not exactly the registered questions')
    extra = dict(answers)
    own = [dict(p,answer=extra.pop(p['mapping'][p['original']])) for p in points]
    summary = probe.tally(own,extra)
    summary.pop('new')
    for row in summary['rows']:
        del row['original']
    return dict(summary,participant_answers=len(answers),reused=0,lookup_only=True,pace=None,
                new_physical_trials=0,model_wait_ns=None)


def crosscheck(points,answers,result):
    """Independent action-level counts, including flips and paired gains and losses."""
    verdicts,choices = {},{}
    by_id = {(r['request'],r['condition']):r for r in result['rows']}
    need(len(by_id)==len(result['rows'])==len(points) and result['points']==len(points) and
         result['requests']==len({p['request'] for p in points}) and result['starts']==len({p['pair'] for p in points}),
         'inconsistent paired denominators')
    for k in CELLS:
        yes = {r['point'] for r in points if answers[r['mapping'][k]]}
        universe = {r['point'] for r in points}
        repeat = yes if k[1]=='-' else universe-yes
        saved = {r['point'] for r in points if r['options']['long' if r['point'] in repeat else 'keep']}
        normal = {r['point'] for r in points if r['condition']=='clean'}
        weak = universe-normal
        require = dict(yes=len(yes),long=len(repeat),rescue=[len(weak&saved),len(weak)],
                       harm=[len(normal-saved),len(normal)],strict_lookup=len(saved),n=len(universe))
        need(require==result['cells'][k], 'different branch lookup')
        for r in points:
            row = by_id[r['request'],r['condition']]
            key = r['point']
            need(row[k]['answer'] is (key in yes) and row[k]['takeover'] is (key in repeat) and
                 row[k]['strict_lookup'] is (key in saved) and row['pair']==r['pair'] and row['side']==r['side'],
                 'inconsistent per-observation decision')
        verdicts[k],choices[k] = saved,repeat
    for name in ('P','F'):
        first,second = verdicts[name+'+'],verdicts[name+'-']
        failed = [r for r in points if r['point'] not in first&second]
        tally = dict(switched=len(choices[name+'+']^choices[name+'-']),both_wordings=len(first&second),
                     both_conditions=result['requests']-len({r['request'] for r in failed}),
                     whole_start=result['starts']-len({r['pair'] for r in failed}))
        need(tally==result['paired'][name],'different paired outcomes')
    before,after = [{(s,key) for s in '+-' for key in verdicts[f+s]} for f in 'PF']
    need(result['transitions']==dict(both=len(before&after),gained=len(after-before),lost=len(before-after),
         neither=2*len(points)-len(before|after)), 'different gains and losses')


def registry(archive):
    spec,points,jobs,_ = probe.locked(archive)
    release = read(HERE/'release.json')
    need(digest(spec)==PLAN and digest(release)==RELEASE and release==probe.authorize(spec,release['issuer']),
         'wrong registry or release')
    return spec,points,jobs,prompts(points,jobs)


def question_set(archive):
    """Organizer only: text and ordered image hashes; never the prior replies or outcomes."""
    return registry(archive)[-1]


def evaluate(archive, path=None, actor=None, seal=None):
    spec,points,jobs,registered = registry(archive)
    if path is None:
        need(actor is None and seal is None,'missing ledger')
        turns = read(HERE/'turns.json')
        ledger,report = probe.measured(spec,points,jobs,turns)
        need(canonical(ledger)==canonical(read(HERE/'ledger.json')) and digest(report)==REPORT==digest(read(HERE/'summary.json')),
             'archived experiment changed')
        answers = {p['mapping'][p['original']]:p['answer'] for p in points}
        answers.update(ledger['answers'])
    else:
        need(actor!=digest(spec['actor']), 'use the original receipt for the archived actor')
        answers = submission(path,actor,seal)
        report = dict(external(points,answers),actor=actor,plan=PLAN,seal=seal)
    need(set(registered)==set(answers), 'different inputs')
    crosscheck(points,answers,report)
    return report


def card(report):
    example = 'actor' not in report
    return dict(panel='forecast',example=example,clock='offline',certified=False,
                source='Qwen3-VL-8B-Instruct (32 archived + 96 complementary replies)' if example else
                       'Participant-supplied Boolean ledger (128 replies, identity not certified)',
                notice='Measured branch lookup only. Not a new physical trial, live intervention or real-time Pace.',
                report_sha256=digest(report),new_model_calls=0,
                **{k:v for k,v in report.items() if k!='rows'})


def text_card(result):
    lines = [f"forecast | {result['points']} handbacks, {result['requests']} instructions",result['source'],result['notice'],
             'P: progress, F: sufficiency of continuing; + positive, - negative statement.',
             'Form | True | Corrective takeover | Rescue (half) | Harm (normal) | Strict lookup']
    for cell in CELLS:
        x = result['cells'][cell]
        lines.append(f"{cell} | {x['yes']} | {x['long']} | {x['rescue'][0]}/{x['rescue'][1]} | "
                     f"{x['harm'][0]}/{x['harm'][1]} | {x['strict_lookup']}/{x['n']}")
    for family,x in result['paired'].items():
        lines.append(f"{family}: action flips {x['switched']}/{result['points']}; both forms "
                     f"{x['both_wordings']}/{result['points']}; both forms in both conditions "
                     f"{x['both_conditions']}/{result['requests']}; whole starts {x['whole_start']}/{result['starts']}")
    t = result['transitions']
    lines.append(f"P to F: gained {t['gained']}, lost {t['lost']} of {sum(t.values())} matched judgments")
    return '\n'.join(lines)
