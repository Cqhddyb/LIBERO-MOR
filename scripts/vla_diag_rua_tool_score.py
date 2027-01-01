"""Public, read-only RGB-tool report. The participant submits data, never a Python module."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent/'experiments/shared/codex-454-rua-rgb-tool'
sys.path.insert(0,str(STUDY))
import score454 as study
from audit454 import need, pin, read, save, valid

PLAN = 'dfbeea703bc63cd69efc8871fd1de82b009a52a1553c14f1cd44f69831358347'
PERMIT = 'a15b4efca930f723ffcb73f3320c05cce43f0bfb8e3b90c0f8f04881a8860aa5'
REPORT = '7e0e360ba235cd4a98fd16f6c9a1a2eba3da988bc3e4e3e4312d959b2994cc1e'
ARCHIVE = '27e669a569216949cead8c52bba8fdcbcc0a9867da66401f7b6cc9f267a157f3'


def submission(path,actor,seal):
    need(valid(actor) and valid(seal) and path.is_file(),'need a ledger, actor and seal')
    def unique(pairs):
        value = dict(pairs)
        need(len(value)==len(pairs),'duplicate ledger field')
        return value
    with path.open('rb') as stream:
        data = stream.read(65537)
    need(len(data)<=65536,'ledger too large')
    try:
        doc = json.loads(data,object_pairs_hook=unique)
    except RecursionError as err:
        raise ValueError('excessive nesting') from err
    need(type(doc) is dict and set(doc)=={'actor','plan','answers'} and doc['actor']==actor
         and doc['plan']==PLAN and type(doc['answers']) is dict and len(doc['answers'])==128
         and all(valid(k) and type(value) is bool for k,value in doc['answers'].items())
         and pin(doc)==seal,'wrong plan, actor, answers or seal')
    return doc


def report(path=None,actor=None,seal=None,output=None):
    plan = read(STUDY/'plan.json')
    need(pin(plan)==PLAN==study.PLAN and pin(read(STUDY/'release.json'))==PERMIT,'unbound tool study')
    if path is not None:
        ledger = submission(path,actor,seal)
    else:
        need(actor is None and seal is None,'missing external ledger')
    archived = path is None or actor==study.identity(plan)
    if archived:
        need(path is None or seal==ARCHIVE,'different answers under the archived identity')
        result = study.check()
        need(pin(result)==REPORT and result['seal']==ARCHIVE and result['release']==PERMIT,'different archive')
    else:
        result = study.external(study.a.verify(),ledger,actor,seal)
    need(result['same_actor'] is archived,'unexpected baseline')
    # Preserve signed native files. Do not present the 452 reference as another entrant's unaided arm.
    summary = dict(result['summary'])
    if not archived:
        summary['arms'] = {k:v for k,v in summary['arms'].items() if k!='unaided'}
        need(summary['add_tool'] is None,'cross-policy gain')
    if output:
        save(output,result)
    label = 'Archived Qwen3-VL-2B-Instruct.' if archived else 'External ledger. No matched unaided baseline.'
    return dict(panel='tool',example=archived,actor=result['actor'],pin=PLAN,seal=result['seal'],
                report_sha256=pin(result),certified=False,new_model_calls=0,new_physical_trials=0,
                notice=label+' Offline only. Strict = measured branch lookup, not new rollouts.',
                tool=plan['score'],outcomes=summary)


def text_card(card):
    tool = card['tool']['stats']
    s = card['outcomes']
    def solo(k):
        arm = tool[k]
        return f"{arm['high']+arm['low']}/{arm['n']}"
    lines = ['tool | RGB readout at hand-back',card['notice'],
             f"Tool alone by state: aligned {solo('aligned')}, swapped {solo('swapped')}",
             'Agent by wording | Correct | Strict | Both wordings | Robust requests | Action flips on rewording']
    for mode in study.MODES:
        if mode not in s['arms']:
            continue
        arm = s['arms'][mode]
        lines.append(f"{mode:16} | {arm['correct']}/{arm['checks']} | {arm['strict_lookup']}/{arm['checks']} | "
                     f"{arm['both_wordings']}/{s['states']} | {arm['robust_requests']}/{s['requests']} | "
                     f"{arm['wording_action_flips']}/{s['states']}")
    add = s['add_tool']
    if add is not None:
        lines.append(f"Adding tool + explanation: corrected {add['gained']}, lost {add['lost']} of {s['wordings']}")
    other,same = s['opposite_advice'],s['same_advice']
    lines.extend([f"Advice reversed: action flips {other['flips']}/{other['n']}, followed both {other['follow_both']}, "
                  f"opposed both {other['oppose_both']}",
                  f"Advice unchanged: action flips {same['flips']}/{same['n']}",
                  'Report SHA-256: '+card['report_sha256']])
    return '\n'.join(lines)
