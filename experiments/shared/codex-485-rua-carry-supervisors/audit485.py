"""Independent recount by packet header, sets of physical IDs, and deadline comparisons."""
from math import ceil
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read485 as r
import audit484 as old
from read485 import HERE, digest, canonical, read, need, clock, age
from audit484 import same, ALL


WORDS = ('at_least','less_than')
VIEWS = ('fresh','old')
WINDOWS = [str(i) for i in range(9)]+['observed']


def timing(rows):
    out = dict(n=len(rows))
    for field,label in [('ns','generation'),('wait_ns','roundtrip')]:
        v = sorted(x[field] for x in rows)
        out[label] = dict(sum_ns=sum(v), p50_ns=v[ceil(.50*len(v))-1], p95_ns=v[ceil(.95*len(v))-1],
                          within_ms={str(k):len(v)-sum(t>k*10**6 for t in v) for k in [50,100,350]})
    return out


def reindex(turns):
    """Start with original prompt construction and capture hashes, not 485's registration order."""
    cfg = read(age.q.HERE/'plan.json')
    frames = age.q.bank.parent.ref.read(age.q.HERE/'physical.json.gz')
    receipts = {x['header']:x for x in turns}
    need(len(receipts)==len(turns)==128, 'missing or duplicate header')
    data = {v:{w:[] for w in WORDS} for v in VIEWS}
    for i in range(32):
        j = cfg['jobs'][2*i]
        text = age.q.bank.task.generate(j['index'],j['role'])[0]['instruction']
        first,now,wrist = frames['units'][2*i]['views']
        for view,front in [('fresh',now),('old',first)]:
            for word in WORDS:
                prompt = age.card.prompt(text,word=='at_least')
                head = age.q.sha(age.q.src.wire.header(prompt,[first,front,wrist]))
                data[view][word].append(receipts.pop(head))
    need(not receipts, 'orphan reply')
    return data


def recount(grid, data, doc, points):
    wins = {}
    choices = {word:{} for word in WORDS}
    rows = []
    for view in VIEWS:
        chunk = data[view]
        item = doc['views'][view]
        wins[view] = local = {lag:{} for lag in WINDOWS}
        batch = chunk['at_least']+chunk['less_than']
        rows.extend(batch)
        same(item['clocks'],timing(batch),'clocks not nested')
        for word in WORDS:
            turns = chunk[word]
            edits = {i for i in ALL if turns[i]['value'] is (word=='less_than')}
            choices[word][view] = edits
            model = item['model'][word]
            observed = [t['wait_ns'] for t in turns]
            ticks = [ceil(t/50_000_000) for t in observed]
            same([model['total_wait_ns'],model['min_lag'],model['max_lag']],
                 [sum(observed),min(ticks),max(ticks)],'lag range')
            for lag in WINDOWS:
                actual = lag=='observed'
                report = model['observed_wait'] if actual else model['hypothetical'][lag]
                waits = observed if actual else [int(lag)*50_000_000]*32
                old.check_decisions(grid,report,edits,waits,trace=actual)
                def action(i):
                    return next((d for d in range(8) if i in edits and waits[i]<=d*50_000_000),8)
                local[lag][word] = {i for i in ALL if grid[i,action(i)]['strict']}
        flips = choices['at_least'][view] ^ choices['less_than'][view]
        same(item['wording_flips'],len(flips),'wrong question inversion')
        truth = {i for i in ALL if not points[i]['progress']['reached']}
        wrong = flips | (truth ^ choices['at_least'][view])
        tt = timing(batch)
        expected = dict(consistent_actions=32-len(flips),both_correct=32-len(wrong),
                        requests_all=16-len({i//2 for i in wrong}),starts_all=4-len({i//8 for i in wrong}),
                        calls=64,roundtrip_ns=tt['roundtrip']['sum_ns'],generated_ns=tt['generation']['sum_ns'],
                        p50_ns=tt['roundtrip']['p50_ns'],p95_ns=tt['roundtrip']['p95_ns'],
                        within_350ms=tt['roundtrip']['within_ms']['350'])
        same(doc['immediate']['by_view'][view],expected,'progress or clock error')
        for lag,hits in local.items():
            hits['both_wordings'] = keep = hits['at_least'] & hits['less_than']
            hits['all_four'] = set(range(16)) - {i//2 for i in ALL-keep}
            same(item['strict'][lag],{k:len(v) for k,v in hits.items()},'changed joint denominator')
    same(doc['clocks'],timing(rows),'pooled clock error')
    for w in WORDS:
        same(doc['immediate'][w],old.audit481.recount(points,choices[w]),'wrong damage or rescue')
    return wins


def compare(a,b):
    result = {}
    for lag in WINDOWS:
        result[lag] = {}
        for key,x in a[lag].items():
            y = b[lag][key]
            n = 16 if key=='all_four' else 32
            result[lag][key] = dict(n=n,both=len(x&y),lost=len(x-y),gained=len(y-x),neither=n-len(x|y))
    return result


def legacy(turns):
    """Send projections through both pre-existing *offline readers*, without policy calls."""
    lookup = {row['packet']:r.project(row) for row in turns}
    actor = r.ACTOR
    ledger = dict(actor=actor,support=age.SUPPORT)
    for v,folder in [('fresh',age.q.HERE),('old',age.HERE)]:
        plan = read(folder/'questions.json')
        ledger[v] = dict(questions=digest(plan),answers=[lookup.pop(m['packet']) for m in plan['registration']])
    need(not lookup,'unmatched packets')
    fresh = dict(actor=actor,**ledger['fresh'])
    return (age.external(ledger,actor,digest(ledger))['model'],clock.external(fresh,actor,digest(fresh))['model'])


def check(doc):
    prior = read(clock.HERE/'report.json')
    need(digest(prior)==r.panel.OUTCOMES, 'wrong physical panel')
    old.check(prior)
    grid,_ = old.physical()
    points = read(age.q.HERE/'ledger.json')
    turns = read(HERE/'turns.json')
    need(doc['actor']==r.ACTOR and doc['control_actor']==age.q.ACTOR and
         doc['input']==r.TURN_SEAL==digest(turns) and doc['plan']==r.IDENTITY and doc['release']==r.RELEASE and
         doc['online_score'] is None and doc['certified'] is False and doc['evidence']=='offline_branch_lookup' and
         [doc[k] for k in ('starts','requests','handoffs','packets','branches')]==[4,16,32,128,288], 'scope changed')
    baseline = read(age.q.HERE/'turns.json')+read(age.HERE/'turns.json')
    need({(t['packet'],t['header']) for t in baseline}=={(t['packet'],t['header']) for t in turns},'different input')
    control = recount(grid,reindex(baseline),doc['control'],points)
    candidate = recount(grid,reindex(turns),doc['candidate'],points)
    for view in VIEWS:
        same(doc['candidate_vs_control'][view],compare(control[view],candidate[view]),'actor reversal')
    for key,g in [('control',control),('candidate',candidate)]:
        same(doc['old_vs_fresh'][key],compare(g['fresh'],g['old']),'camera reversal')
    camera, fresh = legacy(turns)
    same(doc['candidate']['immediate'],camera,'legacy camera mismatch')
    same(doc['candidate']['views']['fresh']['model'],fresh,'legacy clock mismatch')


if __name__=='__main__':
    report = read(HERE/'report.json')
    same(report,r.example(),'packet or result drift')
    check(report)
    print('Independent packet, physical and clock recalc:',digest(report))
