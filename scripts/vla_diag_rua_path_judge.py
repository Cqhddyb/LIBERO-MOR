"""Check causal, rolling evaluator decisions on public Core motions. Not a policy score."""
from collections import Counter
from pathlib import Path
import re
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS),str(SCRIPTS.parent/'experiments/shared/codex-489-core-long-robot-witness')]
from vla_diag_rua_request_judge import read, write, stamp, valid
import check489 as receipts
from proof489 import A, B, OVEN, YELLOW, N, audit486, check, source

SCHEMA = 'rua-path-judge-v1'
KEYS = ('strict','relaxed','bystander')
RULES = ('reference','original_goal','last_frame','separate_certificates','relaxed_as_strict','touch_only_tilt')
STRATA = ('plates','oven_final','oven_development_failures')
NOTICE = ('Evaluator regression only. 14 robot motions at 10 starts, including four earlier failures at one start. '
          'Overlapping ten-step windows, not independent trials or RUA policy scores.')


def word(seq):
    return ''.join('1' if k else '0' for k in seq)


def first(w):
    return w.index('1')+10 if '1' in w else None


def follow(w):
    t = first(w)
    if t is None or t+20>N:
        return None
    return w[t-9:t+11]=='1'*20


def packet(row, specs):
    ev, i = row['events'], row['slot']
    old, new = specs[A,i], specs[B,i]
    oven = row['task']==OVEN
    def labels(ep):
        return [' '.join(x) for x in ep['goal_predicates']]
    def stream(ticks):
        return word(t in ticks for t in range(1,N+1))
    def windows(ticks):
        return stream(receipts.streak(ticks,10))[9:]
    atoms = {}
    for key, intervals in zip(labels(old)+labels(new),ev['atoms'],strict=True):
        flags = receipts.expand(intervals)
        check(atoms.setdefault(key,flags)==flags,'shared atom mismatch')
    contacts = {key:receipts.expand(left)|receipts.expand(right) for key,(left,right) in ev['contact'].items()}
    receiver, nonreceiver = set(),set()
    for name,ticks in contacts.items():
        (receiver if name in new['allowed_receivers'] else nonreceiver).update(ticks)
    tilt = set(range(1,N+1))-receipts.expand(ev['upright'][YELLOW]) if oven else None
    payload = dict(instruction=new['instruction'], required=labels(new), default_required=labels(old),
                   atoms={k:stream(v) for k,v in atoms.items()}, receiver_contact=stream(receiver),
                   nonreceiver_contact=stream(nonreceiver), bystander_tilt=stream(tilt) if oven else None,
                   bystander_finger=stream(contacts.get(YELLOW,set())) if oven else None)
    uid = stamp([SCHEMA,row['trace'],payload])
    met = set.intersection(*(atoms[label] for label in labels(new)))
    answer = dict(id=uid, strict=windows(met-nonreceiver-receiver), relaxed=windows(met-nonreceiver),
                  bystander=windows(tilt) if oven else None)
    official = receipts.recount(row)
    for k in ('strict','relaxed'):
        check((answer[k][-1]=='1')==official[k] and first(answer[k])==official[k+'_first'], 'Core score mismatch')
    check(follow(answer['strict'])==official['strict20'] and
          (follow(answer['strict']) is not None)==official['followed'], 'follow-up mismatch')
    return dict(id=uid,**payload), answer


def build():
    data = receipts.verify()
    eps = audit486.raw_inputs()[0]
    catalog,paths,index = {},[],{}
    counts = Counter()
    for label, batch in data.items():
        for row in batch:
            task = row['task']
            if task not in catalog:
                catalog[task] = source(task,eps)[1]
            q, truth = packet(row,catalog[task])
            group = 'plates' if task!=OVEN else ('oven_final' if label.startswith('oven5-') else 'oven_development_failures')
            counts[group] += 1
            check(q['id'] not in index,'duplicate path')
            index[q['id']] = group, label, row['slot'], truth
            paths.append(q)
    check(counts==dict(zip(STRATA,[5,5,4])),'unexpected motion panel')
    return dict(schema=SCHEMA,paths=sorted(paths,key=lambda q:q['id'])),index


def control(q,rule):
    """Negative controls recomputed directly on chronological strings, not on reference outputs."""
    check(rule in RULES,'invalid judge')
    required = q['default_required'] if rule=='original_goal' else q['required']
    receiver, other = q['receiver_contact'],q['nonreceiver_contact']
    contact = word(a=='1' or b=='1' for a,b in zip(receiver,other))
    tilted = q['bystander_tilt']
    states = {k:[False,False] for k in required}
    strict,relaxed,side = [],[],[]
    width = 1 if rule=='last_frame' else 10
    for t in range(10,N+1):
        clean = '1' not in contact[t-width:t]
        permitted = '1' not in other[t-width:t]
        for key in required:
            met = '0' not in q['atoms'][key][t-width:t]
            keep = rule=='separate_certificates'
            old = states[key]
            states[key] = [(keep and old[0]) or (met and clean), (keep and old[1]) or (met and permitted)]
        a,b = map(all,zip(*states.values()))
        strict.append(b if rule=='relaxed_as_strict' else a)
        relaxed.append(b)
        if tilted is not None:
            detect = rule!='touch_only_tilt' or '1' in q['bystander_finger'][t-10:t]
            side.append(detect and '0' not in tilted[t-10:t])
    return dict(id=q['id'],strict=word(strict),relaxed=word(relaxed),bystander=word(side) if tilted is not None else None)


def compare(expected, received):
    if expected is None:
        check(received is None,'bystander must be null for two requested cups')
        return None
    check(type(received) is str and re.fullmatch('[01]{511}',received),'expected steps 10 through 520')
    early,late = [],[]
    for t,(a,b) in enumerate(zip(expected,received,strict=True),10):
        if a!=b:
            (early if b=='1' else late).append(t)
    a,b = first(expected),first(received)
    direction = ('same' if a==b else 'spurious' if a is None else 'missing' if b is None
                 else 'early' if b<a else 'late')
    return dict(expected_first=a,submitted_first=b,first_class=direction,
                false_positive=len(early),false_negative=len(late),
                first_error=min(early+late,default=None),expected_terminal=expected[-1]=='1',
                submitted_terminal=received[-1]=='1')


def summarize(rows):
    out = dict(paths=len(rows),all_channels_correct=sum(x['exact'] for x in rows),
               strict_without_relaxed=sum(x['strict_without_relaxed'] for x in rows),
               followup_available=sum(x['reference_follow20'] is not None for x in rows),
               followup_disagreements=sum(x['reference_follow20']!=x['submitted_follow20'] for x in rows))
    for key in KEYS:
        vals = [x[key] for x in rows if x[key] is not None]
        if not vals:
            out[key] = None
            continue
        out[key] = dict(paths=len(vals),windows=len(vals)*(N-9),
            false_positive=sum(v['false_positive'] for v in vals), false_negative=sum(v['false_negative'] for v in vals),
            terminal_fp=sum(v['submitted_terminal'] and not v['expected_terminal'] for v in vals),
            terminal_fn=sum(v['expected_terminal'] and not v['submitted_terminal'] for v in vals),
            first=dict(Counter(v['first_class'] for v in vals)))
    return out


def evaluate(answers,index):
    check(type(answers) is list and len(answers)==len(index),'missing or extra path')
    rows,seen = [],set()
    for a in answers:
        check(type(a) is dict and set(a)=={'id',*KEYS} and valid(a['id']) and a['id'] in index and
              a['id'] not in seen, 'unknown, repeated or malformed path')
        uid = a['id']
        seen.add(uid)
        group,label,slot,y = index[uid]
        cols = {k:compare(y[k],a[k]) for k in KEYS}
        rows.append(dict(id=uid,group=group,program=label,start=slot,**cols,
                         exact=all(a[k]==y[k] for k in KEYS),
                         reference_follow20=follow(y['strict']),submitted_follow20=follow(a['strict']),
                         strict_without_relaxed=sum(x=='1' and z=='0' for x,z in zip(a['strict'],a['relaxed']))))
    rows.sort(key=lambda r:r['id'])
    return dict(matches_fixtures=all(r['exact'] for r in rows),all=summarize(rows),
                strata={k:summarize([r for r in rows if r['group']==k]) for k in STRATA},paths=rows)


def card(kit, reports, example, **extra):
    return dict(panel='path-judge',protocol=SCHEMA,kit_sha256=stamp(kit),judges=reports,example=example,
                notice=NOTICE,certified=False,policy_trials=0,**extra)


def example():
    kit,index = build()
    reports = {k:evaluate([control(q,k) for q in kit['paths']],index) for k in RULES}
    check(reports['reference']['matches_fixtures'],'independent stream check failed')
    return card(kit,reports,True)


def export(path):
    kit,_ = build()
    write(path,kit)
    return dict(schema=SCHEMA,evaluator_only=True,paths=len(kit['paths']),kit_sha256=stamp(kit))


def score(ledger,actor,seal):
    check(valid(actor) and valid(seal) and stamp(ledger)==seal,'wrong actor or answer seal')
    kit,index = build()
    check(type(ledger) is dict and set(ledger)=={'schema','kit_sha256','judge_sha256','answers'} and
          ledger['schema']==SCHEMA+'-answers' and ledger['kit_sha256']==stamp(kit) and
          ledger['judge_sha256']==actor,'wrong kit or evaluator')
    return card(kit,{'submitted':evaluate(ledger['answers'],index)},False,judge_sha256=actor,answer_sha256=seal)


def text_card(result):
    lines = [result['notice'],'Kit: '+result['kit_sha256'],
             'Rule | strict final FP/FN | strict windows FP/FN | relaxed windows FP/FN | first strict wrong (paths) | '
             'tilt windows FP/FN | exact paths']
    for name in (*RULES,'submitted'):
        if name not in result['judges']:
            continue
        x = result['judges'][name]['all']
        s = x['strict']
        def errors(k):
            return str(x[k]['false_positive'])+'/'+str(x[k]['false_negative'])
        lines.append(f"{name} | {s['terminal_fp']}/{s['terminal_fn']} | {errors('strict')} | {errors('relaxed')} | "
                     f"{x['paths']-s['first'].get('same',0)} | {errors('bystander')} | {x['all_channels_correct']}/{x['paths']}")
    lines.append('7,154 overlapping windows per goal channel; 4,599 bystander windows. '
                 'Only 5 paths have a complete strict follow-up. Null means not observed.')
    return '\n'.join(lines)
