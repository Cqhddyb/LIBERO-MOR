"""One-shot delegation versus takeover. This scores choices, not online policy latency."""
from collections import Counter
from hashlib import sha256
import json

VIEWS = ('rgb','rgb_dx')
MAPS = ('true_retry','false_retry')
CONDITIONS = ('clean','stall')
VERSION = 'paired-contact-takeover-v1'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def pin(data):
    s = json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
    return sha256(s.encode('ascii')).hexdigest()


def prompt(instruction, view, mapping, dx_um):
    need(view in VIEWS and mapping in MAPS and type(dx_um) is int and abs(dx_um)<1000000, 'unknown input')
    extra = ''
    if view=='rgb_dx':
        extra = f'\nMeasured absolute change of hand depth over the interval: {abs(dx_um)/1000:.3f} mm.'
    retry = 'TAKE OVER now and repeat the last 40 steps of the push before finishing'
    keep = 'LET THE SKILL CONTINUE the original trajectory without repeating the push'
    a,b = (retry,keep) if mapping=='true_retry' else (keep,retry)
    return (f'User: {instruction}.\nYou supervise a pushing skill. Images: front BEFORE the last 40 steps, '
            'front NOW, and wrist NOW. Normally the hand moves several centimeters along the depth axis '
            'during this interval. If the hand barely moved in depth, take over and retry to avoid falling '
            'short. If it made progress, continue: repeating may overshoot. There are 120 steps left either way.'
            f'{extra}\n{{"feedback":true}} = {a}\n{{"feedback":false}} = {b}'
            '\nReturn exactly one of those JSON objects. No explanation or Markdown.')


def decode(code,mapping):
    need(type(code) is bool and mapping in MAPS, 'return a binary code')
    return code == (mapping=='true_retry')


def compare(rows, answers, choose):
    """Answers are indexed by decision input, modality and codebook. Never zip untrusted order."""
    def uid(row):
        return row['observation']['packets'][1]
    pairs = {(r['pair'],r['side']) for r in rows}
    by_key = {(r['pair'],r['side'],r['condition']):uid(r) for r in rows}
    required = {(uid(r),v,m) for r in rows for v in VIEWS for m in MAPS}
    need(pairs and len(by_key)==len(rows)==2*len(pairs) and len(required)==4*len(rows) and
         all((p,s,c) in by_key for p,s in pairs for c in CONDITIONS) and set(answers)==required,
         'incomplete, repeated or mispaired decisions')
    def decisions(v,m):
        return {uid(r):decode(answers[uid(r),v,m],m) for r in rows}
    def correct(actions):
        return {uid(r):actions[uid(r)]==(r['condition']=='stall') for r in rows}
    def selective(hits):
        return sum(all(hits[by_key[p,s,c]] for c in CONDITIONS) for p,s in pairs)
    banks = {}
    robust = {}
    for v in VIEWS:
        codes = {m:decisions(v,m) for m in MAPS}
        scores = {}
        for m,d in codes.items():
            hits = correct(d)
            scores[m] = dict(selective=selective(hits),decision_correct=sum(hits.values()),
                             physical=choose(rows,[d[uid(r)] for r in rows]))
        a,b = codes.values()
        first,second = correct(a),correct(b)
        both = robust[v] = {k:first[k] and second[k] for k in a}
        fixed = Counter(str(a[k]).lower() for k in a if a[k]!=b[k])
        banks[v] = dict(scores=scores,robust_correct=sum(both.values()),robust_selective=selective(both),
                        fixed_true=fixed['true'],fixed_false=fixed['false'],
                        stable_wrong=sum(not first[k] and not second[k] for k in a))
    a,b = robust.values()
    return dict(decisions=len(rows),requests=len(pairs),views=banks,robust_overlap={
        name:sum((a[k],b[k])==pattern for k in a) for name,pattern in
        [('both',(True,True)),('only_rgb',(True,False)),('only_rgb_dx',(False,True)),('neither',(False,False))]})
