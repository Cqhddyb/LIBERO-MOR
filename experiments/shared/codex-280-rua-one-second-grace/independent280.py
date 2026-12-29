"""Independent standard-library recount from posted source slots and measured event fields."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-279-rua-early-return'))
import independent279 as parent
from independent279 import BASE,check,canonical,fingerprint,get,prev

PLAN = 'd3de706418ec788712eb75c6da9698b32376a5ec424677cae1ca830df220f640'
PILOT = '52ce22d8bab56bbcbac04df4e71d9563a2fb7fd77babdc3707119b26a4c8e056'
REST = 'f8129161e9edc28bf40304a5a4f2d8448ba1183590c527352b576fac77dad08e'
ARMS = ['continue','immediate','delayed']


def compare(triples):
    stats = {}
    flags = []
    for j,arm in enumerate(ARMS):
        rebuilt = [prev.rebuild(row[j]) for row in triples]
        counts = parent.tally(rebuilt)
        counts['low_impact'] = counts.pop('tolerant')
        counts['held20'] = counts.pop('strict20')
        counts.pop('lost_after_pass')
        counts.pop('n')
        stats[arm] = counts
        flags.append([f for f,s in rebuilt])
    tables = {}
    for k in ['strict','tolerant']:
        sets = [{i for i,x in enumerate(values) if x[k]} for values in flags]
        comparisons = {ARMS[i]:dict(gained=len(sets[2]-sets[i]),lost=len(sets[i]-sets[2])) for i in (0,1)}
        bits = [4*(i in sets[0])+2*(i in sets[1])+(i in sets[2]) for i in range(len(triples))]
        tables[k] = dict(patterns={format(i,'03b'):bits.count(i) for i in range(8)},delayed_vs=comparisons)
    return dict(n=len(triples),arms=stats,paired=tables)


def rebuild():
    parent.rebuild()
    plan,first,rest = [get(HERE,n) for n in ('plan','pilot','rest')]
    check(len(first)==2 and len(rest)==100 and fingerprint(first)==PILOT and fingerprint(rest)==REST and
          fingerprint(plan)==PLAN and plan['parent']==parent.PLAN,'unsealed sources')
    names = ['control','pilot']+['shard%d'%k for k in range(6)]
    base = {v['ticket']['slot']:v for name in names for v in get(BASE,name) if v['ticket']['mode']=='f32'}
    prev_plan = get(parent.HERE,'plan')
    ancestor = {v['slot']:v for v in prev_plan['paths'] if v['mode']=='command'}
    active = {v['ticket']['key']:v for name in ('pilot','rest') for v in get(parent.HERE,name)}
    delayed = {j['slot']:j for j in plan['paths']}
    records = {v['ticket']['key']:v for v in first+rest}
    check(list(records)==plan['order'] and set(base)==set(ancestor)==set(delayed),'missing or misordered')
    data = {}
    for side,source in enumerate(('tbd','molmo')):
        all_rows,changed,ends = [],[],[]
        missing = horizon = over = 0
        categories = Counter()
        for i in sorted(k for k in base if k%2==side):
            ref = base[i]
            before = ancestor[i]
            row = delayed[i]
            opened = before['trigger']
            check(opened==row['opening'] and row['source']==source and row['parent']==ref['ticket']['parent'],
                  'different opening or request')
            immediate = active[before['key']] if 'key' in before else ref
            if opened is None or opened>=260:
                check(row['reuse']==ref['replay'],'bad reuse')
                missing += opened is None
                horizon += opened==260
                over += opened is not None and opened>260
                all_rows.append((ref,immediate,ref))
                continue
            rec = records.pop(row['key'])
            host = rec['host']
            t = opened+20
            p = rec['physical']
            check(host['opening']==opened and host['skill']==t==host['event']['end'] and
                  host['direct']==280-t and host['event']['returned'] is host['stale_refused'] is True and
                  rec['prefix']==row['states'] and rec['replay']==fingerprint(p) and
                  p['commands_sha256']==row['commands'],'wrong delivery')
            hit = p['process']['terminal']['strict_first']
            label = 'never' if hit is None else 'after_return' if hit>t else 'before_or_at_return'
            categories[label+('_strict' if prev.rebuild(rec)[0]['strict'] else '_not_strict')] += 1
            ends.append(t)
            changed.append((ref,immediate,rec))
            all_rows.append(changed[-1])
        check(len(all_rows)==63,'wrong source size')
        data[source] = dict(all=compare(all_rows),changed=compare(changed),no_opening=missing,at_limit=horizon,
                            too_late=over,handback=dict(first=min(ends),last=max(ends),skill_ticks=sum(ends),
                                                     direct_ticks=sum(280-t for t in ends),arrival=dict(categories)))
    check(not records,'extra rows')
    return dict(schema='rua-grace-results-v1',plan=PLAN,receipts=fingerprint(first+rest),steps=280,hz=20,delay=20,
                original_score=None,excluded_pairs=5,starts=63,new_policy_calls=0,new_controls=102,
                verified_returns=102,by_source=data)


if __name__=='__main__':
    print(canonical(rebuild()).decode())
