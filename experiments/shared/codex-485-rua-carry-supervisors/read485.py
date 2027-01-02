"""Pair two supervisors on the same packets and the same measured action windows.

This is not a policy runner. Each question is a separate intervention, never a
vote, and no wall time is added to a trajectory or to another clock.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import panel485 as panel
from panel485 import HERE, ARMS, age, clock, digest, read, need, canonical, valid

WORDS = age.base.POLARITY
SLOTS = tuple(map(str, clock.SLOTS)) + ('observed',)
IDENTITY = '33049da6228138e7da08301cefb77727e0a939abd94cce83569bd3636b23f611'
ACTOR = '1e5e51f3feeb6ff15fc4c230b5d9c1a6c2da1eb79ea38bc762b3a83eaa5c1d6d'
RELEASE = '6996f10f041c18f553e5f24c2c757adb167e5df58c83747b746707ef2f2c8569'
TURN_SEAL = 'f68077f4304dfe29ad3cba08e64b42ad29ea5996d205d6be805cb7fd773b762b'
FIELDS = ('header','packet','value','ns','wait_ns')


def times(turns):
    """Nearest ranks, not interpolation. Generation occurs during round trip."""
    n = len(turns)
    need(n > 0 and all(type(t['ns']) is type(t['wait_ns']) is int and
                       0 < t['ns'] <= t['wait_ns'] < 120_000_000_000 for t in turns), 'invalid clocks')
    def one(key):
        ts = sorted(t[key] for t in turns)
        def rank(percent):
            return ts[(n*percent - 1)//100]
        return dict(sum_ns=sum(ts), p50_ns=rank(50), p95_ns=rank(95),
                    within_ms={str(b):sum(t<=b*1_000_000 for t in ts) for b in (50,100,350)})
    return dict(n=n, generation=one('ns'), roundtrip=one('wait_ns'))


def cases(matrix, answers, view, lag):
    """Return paired Boolean vectors, preserving point and within-request ordering."""
    need(view in ARMS and lag in SLOTS and len(matrix)==32, 'unknown arm or lag')
    hit = {}
    for positive,name in WORDS.items():
        row = []
        for i,paths in enumerate(matrix):
            turn = answers[view][i,positive]
            edit = age.card.choose(turn['value'],positive)
            d = clock.old.budget.elapsed_ticks(turn['wait_ns']) if lag=='observed' else int(lag)
            row.append(paths[min(8,d) if edit else 8].strict)
        hit[name] = row
    hit['both_wordings'] = [a and b for a,b in zip(hit['at_least'],hit['less_than'],strict=True)]
    both = hit['both_wordings']
    hit['all_four'] = [a and b for a,b in zip(both[::2],both[1::2],strict=True)]
    return hit


def participant(matrix, points, answers):
    need(set(answers)==set(ARMS), 'missing camera condition')
    immediate = age.evaluate(points,answers)
    views = {}
    vectors = {}
    for view in ARMS:
        turns = answers[view]
        models = clock.answer_card(matrix,turns)
        vectors[view] = {lag:cases(matrix,answers,view,lag) for lag in SLOTS}
        counts = {lag:{k:sum(v) for k,v in h.items()} for lag,h in vectors[view].items()}
        for name,m in models.items():
            for lag,n in counts.items():
                s = m['observed_wait'] if lag=='observed' else m['hypothetical'][lag]
                need(s['strict']['hits']==n[name], 'clock and paired scores differ')
            ref = immediate[name][view]['strict']
            first = m['hypothetical']['0']['strict']
            need(all(first[k]==ref[k] for k in ('hits','rescue','harm')), 'immediate score drift')
        views[view] = dict(wording_flips=32-immediate['by_view'][view]['consistent_actions'],
                           clocks=times(list(turns.values())),strict=counts,model=models)
    ledger = [t for name in ARMS for t in answers[name].values()]
    return dict(immediate=immediate, clocks=times(ledger), views=views), vectors


def contrast(first, second):
    return {lag:{k:age.transitions(first[lag][k],second[lag][k]) for k in first[lag]} for lag in SLOTS}


def compare(actor, seal, points, control, candidate):
    need(valid(actor) and actor!=age.q.ACTOR and valid(seal), 'not a different actor or unbound answers')
    matrix, _ = clock.load()
    need([(r['start'],r['role'],r['lost']) for r in points]==clock.POINTS, 'shuffled support')
    left, base = participant(matrix,points,control)
    right, other = participant(matrix,points,candidate)
    reference = read(clock.HERE/'report.json')
    need(digest(reference)==panel.OUTCOMES and canonical(left['views']['fresh']['model'])==canonical(reference['model'])
         and digest(read(age.HERE/'report.json'))==clock.sparse.CAMERA and
         canonical(left['immediate'])==canonical(read(age.HERE/'report.json')['model']), '2B controls changed')
    return dict(panel='carry-supervisors', version=panel.VERSION, actor=actor, control_actor=age.q.ACTOR,
                input=seal, camera=clock.sparse.CAMERA, physical_clock=panel.OUTCOMES, hz=20, starts=4,
                requests=16, handoffs=32, packets=128, branches=288, stale_ticks=21,
                control=left, candidate=right, candidate_vs_control={v:contrast(base[v],other[v]) for v in ARMS},
                old_vs_fresh=dict(control=contrast(base['fresh'],base['old']),candidate=contrast(other['fresh'],other['old'])),
                evidence='offline_branch_lookup', certified=False, online_score=None)


def controls():
    cfg, jobs, points, fresh = age.registered()
    old = age.q.check_answers(cfg,jobs,read(age.HERE/'turns.json'))
    return points,dict(fresh=fresh,old=old)


def archive():
    spec, jobs = panel.locked()
    permit = read(HERE/'release.json')
    need(digest(spec)==IDENTITY and digest(permit)==RELEASE and permit['actor']==digest(spec['actor'])==ACTOR and
         canonical(permit)==canonical(panel.authorize(spec,permit['issuer'])), 'wrong release')
    replies = read(HERE/'turns.json')
    need(digest(replies)==TURN_SEAL, 'unsealed answers')
    return panel.join(spec,jobs,replies)


def example():
    points, left = controls()
    return dict(compare(ACTOR,TURN_SEAL,points,left,archive()),release=RELEASE,plan=IDENTITY)


def project(row):
    return {k:row[k] for k in FIELDS}


def external(ledger, actor, seal):
    """Same two-view ledger as camera-age-score. No actor or elapsed time is certified here."""
    need(actor not in (age.q.ACTOR,panel.peer.SNAPSHOT,ACTOR), 'use the published examples for enrolled actors')
    prior = age.external(ledger,actor,seal)
    points, left = controls()
    seen = {digest(project(row)) for answers in (left,archive()) for arm in ARMS for row in answers[arm].values()}
    candidate = {}
    for view, jobs in [('fresh',age.panel.controls()[1]),('old',age.registered()[1])]:
        rows = ledger[view]['answers']
        need(seen.isdisjoint(map(digest,rows)), 'receipt copied from reference')
        candidate[view] = {(j['pair'],j['positive']):t for j,t in zip(jobs,rows,strict=True)}
    result = compare(actor,seal,points,left,candidate)
    need(canonical(result['candidate']['immediate'])==canonical(prior['model']), 'camera reader disagrees')
    return result


def text_card(doc):
    lines = ['4 starts, 16 requests, 32 hand-backs, 128 matched packets per actor. Offline; NOT an online score.',
             'At least / less than are separate questions. All four = both wordings x both losses per request.',
             'A = Qwen3-VL-2B-Instruct. B = '+('Qwen3-VL-8B-Instruct.' if 'release' in doc else 'external submission.'),
             'Actor view | immediate strict /32 (rescued, harmed /16) | wording flips /32 | all four /16 at 0, 50, 100 ms, measured']
    for tag, side in [('A','control'),('B','candidate')]:
        obj = doc[side]
        for v in ARMS:
            r = obj['views'][v]
            marks = [obj['immediate'][name][v]['strict'] for name in WORDS.values()]
            cells = ' / '.join(f"{x['hits']:2d} (+{x['rescue']}, -{x['harm']})" for x in marks)
            joint = ', '.join(str(r['strict'][d]['all_four']) for d in ('0','1','2','observed'))
            lines.append(f"{tag}    {v:5} | {cells} | {r['wording_flips']:2d} | {joint}")
        for v in ARMS:
            pos, neg = [obj['immediate'][name][v] for name in WORDS.values()]
            yes = 32 - pos['patches'] + neg['patches']
            open_calls = sum(m['observed_wait']['has_authority'] for m in obj['views'][v]['model'].values())
            lines.append(f"{tag} {v}: true {yes}/64; changed action across losses (at least / less than) "
                         f"{pos['action_changed_across_doses']}/16 / {neg['action_changed_across_doses']}/16; "
                         f"measured writable {open_calls}/64.")
        times_ = obj['clocks']['roundtrip']
        cov = ', '.join(str(times_['within_ms'][str(b)]) for b in (50,100,350))
        lines.append(f"{tag} round trip p50/p95 {times_['p50_ns']/1e6:.1f}/{times_['p95_ns']/1e6:.1f} ms; "
                     f"within 50, 100, 350 ms /128: {cov}")
    for v in ARMS:
        shifts = doc['candidate_vs_control'][v]['0']
        changes = ', '.join(f"{name} +{shifts[name]['gained']}/-{shifts[name]['lost']}" for name in WORDS.values())
        lines.append(f"Immediate B vs A, {v}: {changes}. Same-point changes, not additional trials.")
    return '\n'.join(lines)


if __name__ == '__main__':
    report = example()
    need(canonical(read(HERE/'report.json'))==canonical(report),'changed report')
    print(text_card(report))
    print('report',digest(report))
