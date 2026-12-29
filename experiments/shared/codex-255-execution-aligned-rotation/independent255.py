"""Second reader: stdlib only. Rebuild the schedule and recount individual labels."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-152-target-rotation'
PIN = '52ab80976f3c24810f9f93e6a39df3a10d063ff81a36e17b4d41dcb75f5933b5'
HISTORY = '8d9907914dbb9bdd2dca181a5faa73cc253d1f10a6fbf6b9cb2074dd68958050'


def sha(x):
    return sha256(json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def check(ok):
    if not ok:
        raise ValueError('independent rotation audit failed')


def rebuild(samples, held):
    # Independent construction of the four sampling strata.
    table = {}
    for i, row in enumerate(samples):
        s, start, layout, target = row['key']
        check(s in (0,1,2) and 20 <= start < 40 and target in ('A','B'))
        obj = s if target == 'A' else (s-1) % 3
        check(obj != held)
        table.setdefault((obj, layout), []).append(i)
    check(len(table) == 4 and sorted(map(len, table.values())) == [20]*4)
    rng = random.Random(61521)
    blocks = []
    for i in range(20):
        rows = [table[k][i] for k in sorted(table)]
        times = [0] + rng.sample(range(1, 235), 59)
        rng.shuffle(times)
        new = times[:]
        slots = [j for j, t in enumerate(times) if t%10]
        for t in range(0, 235, 10):
            if t not in times:
                new[slots.pop(0)] = t
        check(len(slots) == 36 and len(set(new)) == 60)
        blocks.append((rows, times, new))
    a, b = [], []
    for j in range(60):
        rng.shuffle(blocks)
        for indices, old, new in blocks:
            for i in indices:
                a.append([i, old[j]])
                b.append([i, new[j]])
    return a, b


def recount(samples, stream, width):
    starts = [[] for _ in samples]
    for i, t in stream:
        starts[i].append(t)
    roster = []
    hist, totals = Counter(), Counter(decisions=0, ticks=0, draws=0, exact_decisions=0,
                                      exact_ticks=0, prefix_slots=0, supervised_slots=0)
    events = {k:Counter(exact=0,prefix_other=0,distant=0,any_label=0) for k in ('close','release')}
    both = Counter(exact=0, any_label=0)
    for row, ts in zip(samples, starts, strict=True):
        roster.append(dict(id='-'.join(map(str, row['key'])), length=235, execute=10, chunk=50,
                           offsets=ts, events={'close':65, 'release':187}, supervised=width))
        support = [[] for _ in range(235)]
        for start in ts:
            for t in range(start, min(235, start+width)):
                support[t].append(start)
        matched = {t//10*10 for t, possible in enumerate(support) if t//10*10 in possible}
        hist[str(len(matched))] += 1
        totals.update(dict(draws=len(ts), ticks=len(support), decisions=24, exact_decisions=len(matched),
                           exact_ticks=sum(10*(t//10) in options for t, options in enumerate(support)),
                           prefix_slots=sum(t-start < 10 for t, options in enumerate(support) for start in options),
                           supervised_slots=sum(map(len, support))))
        for name, t in [('close',65), ('release',187)]:
            events[name]['any_label'] += int(bool(support[t]))
            for start in support[t]:
                kind = 'exact' if start%10 == 0 and t-start < 10 else ('prefix_other' if t-start < 10 else 'distant')
                events[name][kind] += 1
        both['exact'] += int(60 in matched and 180 in matched)
        both['any_label'] += int(bool(support[65] and support[187]))
    return dict(roster=sha(roster), demonstrations=len(samples), counts=totals, exact_histogram=hist,
                events=events, all_events=both)


def verify(doc):
    history = load(OLD/'training.json')
    check(sha(history) == HISTORY == doc['parent'] and len(doc['arms']) == 3)
    commands = {}
    for h, arm in enumerate(doc['arms']):
        spec = load(OLD/f'arm{h}.json')
        check(sha(spec) == history[h]['inputs'] == arm['inputs'])
        check(spec['identity']['fit'] == arm['controls'])
        rows = spec['samples']
        for row in rows:
            key = '-'.join(map(str, row['key']))
            check(commands.setdefault(key, row['files']['action']) == row['files']['action'])
        old, new = rebuild(rows, h)
        check(sha(old) == history[h]['schedule'] == arm['observed_schedule'])
        check(sha(new) == arm['planned_schedule'])
        check(sum(a != b for a,b in zip(old,new,strict=True)) == arm['replaced'])
        for schedule, window, field in [(old,50,'observed'),(new,10,'planned')]:
            check(sha(recount(rows, schedule, window)) == sha(arm[field]))
    check(len(commands) == 120)
    source = load(HERE/'commands.json')
    check(source['binding'] == sha([[k, v, [65,187]] for k,v in sorted(commands.items())]))
    check(sha(source) == doc['commands'] and sha(doc) == PIN)
    return sha(doc)


if __name__ == '__main__':
    print(verify(load(HERE/'design.json')))
