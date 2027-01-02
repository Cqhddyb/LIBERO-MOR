"""Compare two supervisors on your own complete two-loss hand-back experiment.

No policy, simulator or private reference images required. Both actors must
receive each same packet. The host, not this offline reader, must establish
capture times, physical evidence, actor identity and the two statements' meaning.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_rua_recovery_clock import classify, CATEGORIES

VIEWS = ('fresh','old')
WORDS = ('at_least','less_than')
VERSION = 'paired-handbacks-v1'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    text = json.dumps(data,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False)
    return sha256(text.encode('ascii')).hexdigest()


def unique(pairs):
    doc = dict(pairs)
    need(len(doc)==len(pairs),'duplicate JSON key')
    return doc


def stamp(token):
    return isinstance(token,str) and re.fullmatch('[0-9a-f]{64}',token) is not None


def fields(row, keys):
    need(type(row) is dict and set(row)==set(keys),'missing, extra or unexpected fields')


def validate(doc, seal):
    need(digest(doc)==seal,'wrong input commitment')
    fields(doc,['version','actors','period_ns','grant_ticks','loss_ticks','requests'])
    actors, period, grant, loss = [doc[k] for k in ('actors','period_ns','grant_ticks','loss_ticks')]
    need(doc['version']==VERSION and type(actors) is list and len(actors)==2 and all(map(stamp,actors))
         and actors[0]!=actors[1],'need two distinct actor commitments')
    need(type(period) is type(grant) is int and min(period,grant)>0,'bad period or grant')
    need(type(loss) is list and len(loss)==2 and all(type(x) is int for x in loss) and 0<=loss[0]<loss[1],
         'need increasing loss doses')
    groups = doc['requests']
    need(type(groups) is dict and groups and all(map(stamp,groups)), 'missing request IDs')
    points = set()
    for pair in groups.values():
        fields(pair,map(str,loss))
        for point in pair.values():
            fields(point,('point','strict',*VIEWS))
            key, paths = point['point'],point['strict']
            need(stamp(key) and key not in points, 'duplicate or invalid point')
            points.add(key)
            need(type(paths) is list and len(paths)==grant+1 and all(type(b) is bool for b in paths),
                 'need a measured strict bit at every lag plus fallback')
            for view in VIEWS:
                fields(point[view],WORDS)
                for answers in point[view].values():
                    fields(answers,actors)
                    for row in answers.values():
                        fields(row,('packet','value','ns','wait_ns'))
                        need(stamp(row['packet']) and type(row['value']) is bool and
                             type(row['ns']) is type(row['wait_ns']) is int and 0<row['ns']<=row['wait_ns'],
                             'invalid reply or elapsed time')
                    need(answers[actors[0]]['packet']==answers[actors[1]]['packet'],'different input packets')
                need(point[view][WORDS[0]][actors[0]]['packet']!=point[view][WORDS[1]][actors[0]]['packet'],
                     'the complementary questions must differ')


def evaluate(doc, actor, view, lag):
    """Keep request membership explicit, even if the ledger is reordered."""
    hits = {w:set() for w in WORDS}
    edits = {w:set() for w in WORDS}
    stats = {w:dict(rescued=0,harmed=0,writable=0,writes=0,reasons=dict.fromkeys(CATEGORIES,0)) for w in WORDS}
    at_risk = 0
    for key,pair in doc['requests'].items():
        for dose,point in pair.items():
            at_risk += point['strict'][-1]
            for word in WORDS:
                answer = point[view][word][actor]
                edit = answer['value'] if word=='less_than' else not answer['value']
                wait = answer['wait_ns'] if lag=='observed' else int(lag)*doc['period_ns']
                decision = classify(point['strict'],edit,wait,period_ns=doc['period_ns'])
                s = stats[word]
                s['reasons'][decision['reason']] += 1
                s['rescued'] += decision['selected'] and not decision['fallback']
                s['harmed'] += decision['fallback'] and not decision['selected']
                s['writable'] += decision['remaining']>0
                s['writes'] += decision['would_write']
                if edit:
                    edits[word].add((key,dose))
                if decision['selected']:
                    hits[word].add((key,dose))
    n = 2*len(doc['requests'])
    for w in WORDS:
        stats[w].update(strict=len(hits[w]),selected_patch=len(edits[w]),
                        dose_flips=sum(sum((k,d) in edits[w] for d in pair)==1 for k,pair in doc['requests'].items()))
        need(len(hits[w])==at_risk+stats[w]['rescued']-stats[w]['harmed'],'unpaired outcome')
    hits['both_wordings'] = hits['at_least'] & hits['less_than']
    hits['all_four'] = {k for k,pair in doc['requests'].items() if all((k,d) in hits['both_wordings'] for d in pair)}
    return dict(n=n,fallback_pass=at_risk,fallback_fail=n-at_risk,wording_flips=len(edits['at_least']^edits['less_than']),
                both_wordings=len(hits['both_wordings']),all_four=len(hits['all_four']),**stats),hits


def compare(doc, seal):
    validate(doc,seal)
    reference,candidate = doc['actors']
    requests = len(doc['requests'])
    def transitions(x,y):
        out = {}
        for k,a in x.items():
            b = y[k]
            n = requests if k=='all_four' else 2*requests
            out[k] = dict(n=n,both=len(a&b),lost=len(a-b),gained=len(b-a),neither=n-len(a|b))
        return out
    rows = {}
    for lag in [*map(str,range(doc['grant_ticks']+1)),'observed']:
        cards = {}
        wins = {}
        for v in VIEWS:
            a,x = evaluate(doc,reference,v,lag)
            b,y = evaluate(doc,candidate,v,lag)
            cards[v] = dict(reference=a,candidate=b,candidate_vs_reference=transitions(x,y))
            wins[v] = dict(reference=x,candidate=y)
        cards['old_vs_fresh'] = {k:transitions(wins['fresh'][k],wins['old'][k]) for k in wins['fresh']}
        rows[lag] = cards
    return dict(input=seal,actors=doc['actors'],period_ns=doc['period_ns'],grant_ticks=doc['grant_ticks'],
                loss_ticks=doc['loss_ticks'],requests=requests,handoffs=requests*2,comparisons=rows,
                evidence='offline_branch_lookup',certified=False,online_score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--ledger',type=Path,required=True)
    cli.add_argument('--seal',required=True)
    args = cli.parse_args()
    try:
        print(json.dumps(compare(json.loads(args.ledger.read_bytes(),object_pairs_hook=unique),args.seal),
                         sort_keys=True,allow_nan=False))
    except (ValueError, OSError) as error:
        cli.error(str(error))
