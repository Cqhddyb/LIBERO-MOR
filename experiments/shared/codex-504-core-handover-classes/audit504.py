"""Standard library audit. Compare public labels by index; no imports from the reader."""
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-503-core-recovery-clock'))
import audit503 as prior
from audit503 import load, check

NATIVE = ('openvla_oft', 'pi05', 'univla', 'groot_n1', 'cogact', 'pi0_fast', 'smolvla',
          'intact_zero', 'tbdvla', 'molmoact2_libero')
REF = 'external_03'


def verify(doc):
    old = prior.population()
    eps, loc, ledger, _, proof = old
    raw = load(HERE/'classes.json', '28e1eaa4e7b2e07a3f6c6a8b4a17f6385079e49e911dbe77a8d58bdbb4d52b1b')
    data = doc['native']
    check(doc['proof'] == sha256((HERE/'classes.json').read_bytes().strip()).hexdigest()
          and doc['source_clock'] == sha256((prior.HERE/'report.json').read_bytes().strip()).hexdigest()
          and doc['deadline'] == 60 and not doc['additional_rollouts'], 'source/deadline')
    check(raw['order'] == [*NATIVE, REF], 'participant order')
    labels = dict(zip(raw['order'], raw['classes'], strict=True))
    tests, layouts, applicable = {}, {}, {}
    for i,e in enumerate(eps):
        tests.setdefault(e['probe'],set()).add(i)
        t = e['task_uid'], e['init_index'], e['probe'] in ('C1_spatial','C1C2_swapped_B')
        layouts.setdefault(t,set()).add(i)
    check(len(layouts)==155, 'layout count')
    for m,col in labels.items():
        applicable[m] = {i for i,x in enumerate(col) if x is not None}
        expected = {i for i,b in enumerate(ledger['models'][m]['core']) if b!='-'} if m!=REF else set(range(560))
        check(applicable[m]==expected and len(col)==560, 'ineligible position')
        if m != REF:
            repeated = [k & expected for k in layouts.values() if len(k & expected)>1]
            bad = [sorted(sel) for sel in repeated if len({col[i] for i in sel})>1]
            check(data['within'][m]==dict(applicable=len(expected), repeated_layouts=len(repeated),
                  consistent=len(repeated)-len(bad), conflicting_positions=bad), 'repeat consistency')
    for indices in layouts.values():
        order = {}
        for m in labels:
            for i in sorted(indices & applicable[m]):
                code = labels[m][i]
                check(type(code) is int and order.setdefault(code, len(order)) == code, 'class sequence')
    for g, same in zip(proof['groups'],proof['common_start'],strict=True):
        seen = set()
        for m in NATIVE:
            state, = {labels[m][i] for i in loc[g]}
            seen.add(state)
        check(same is (len(seen)==1), 'prior shared handovers')

    def contrast(people):
        common = set.intersection(*(applicable[m] for m in people))
        first, *others = people
        mismatches = set().union(*({i for i in common if labels[first][i]!=labels[m][i]} for m in others))
        def tally(k):
            active = k & common
            return dict(shared=len(active), equal=len(active-mismatches),
                        status='unavailable' if not active else 'mismatch' if active & mismatches else 'match')
        return dict(participants=list(people),overall=tally(common),by_probe={k:tally(v) for k,v in tests.items()})

    pairs = list(combinations(NATIVE,2))
    groups = [NATIVE[:8], NATIVE[8:]]
    check(data['all']==contrast(NATIVE) and data['pairs']==list(map(contrast,pairs)), 'native comparisons')
    check(doc['batches']==list(map(contrast,groups)) and doc['external_only']==[contrast((m,REF)) for m in NATIVE],
          'batch and external comparisons')
    support = {m: prior.participant(m,old)[1:3] for m in NATIVE}
    tasks = {g:eps[ids[0]]['task_uid'] for g,ids in loc.items()}
    for names,r in zip(groups+pairs,doc['recovery'],strict=True):
        aligned = {g for g,ids in loc.items() if len({labels[m][i] for m in names for i in ids})==1}
        drops = aligned.intersection(*(support[m][1]['confirmed'] for m in names))
        full = drops.intersection(*(support[m][0][60][0] for m in names))
        clean = full.intersection(*(support[m][1]['clean'] for m in names))
        def measure(k):
            events = [full & support[m][0][60][1][k] for m in names]
            return dict(each=list(map(len,events)), all=len(set.intersection(*events)), none=len(full-set.union(*events)),
                        only=[len(s.difference(*(events[:j]+events[j+1:]))) for j,s in enumerate(events)])
        result = {k:measure(k) for k in ('hit','hit_and_strict','strict')} if full else None
        check(r==dict(participants=list(names),same_start=len(aligned),confirmed=len(drops),full=len(full),
                      also_clean=len(clean),groups=sorted(full),events=result,
                      by_task={t:len({g for g in full if tasks[g]==t}) for t in set(tasks.values())}),
              'paired support, deadline or cell')


if __name__ == '__main__':
    verify(load(HERE/'report.json'))
    print('Recounted all probes, 45 native pairs, both batches, 10 external links and all H+60 partitions.')
