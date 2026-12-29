"""Full-panel denominators. No file loading, queue interaction or scoring command."""
from collections import defaultdict
from math import fsum
from statistics import median


def _require(ok,why):
    if not ok:
        raise ValueError(why)


def _rate(flags):
    flags = list(flags)
    _require(all(type(x) is bool for x in flags),'expected observed booleans')
    n = len(flags)
    return dict(yes=sum(flags),n=n,rate=sum(flags)/n if n else None)


def _group(rows):
    events = [row['event'] for row in rows]
    starts,goals = defaultdict(list),defaultdict(list)
    for row in rows:
        starts[row['start']].append(row['event']['strict'])
        goals[row['semantic']].append(row['event']['strict'])
    _require(all(len(v)==2 for v in starts.values()),'incomplete opposite direction')
    reached = [e for e in events if e['first_strict'] is not None]
    observed = [e['strict20'] for e in reached if e['followed']]
    for e in events:
        t = e['first_strict']
        _require(t is None or (type(t) is int and 10<=t<=560),'bad first confirmation')
        _require(e['followed'] is (t is not None and t<=540) and (e['strict20'] is not None)==e['followed']
                 and e['lost'] is (None if t is None else not e['strict']) and (not e['strict'] or t is not None),
                 'bad observation mask')
    cross = {label:sum(e['strict'] is x and e['tolerant'] is y for e in events)
             for label,x,y in [('both',True,True),('strict_only',True,False),
                               ('tolerant_only',False,True),('neither',False,False)]}
    def distribution(values):
        samples = list(values)
        return dict(total=fsum(samples),median=median(samples))
    clocks = {key:distribution(r['clock'][key] for r in rows) for key in
              ('wall_s','sim_s','wall_minus_sim_s','blocked_s')}
    return dict(requests=len(rows),strict=_rate(e['strict'] for e in events),
                tolerant=_rate(e['tolerant'] for e in events),strict_by_tolerant=cross,
                starts=dict(n=len(starts),both=sum(all(v) for v in starts.values()),
                            one=sum(sum(v)==1 for v in starts.values()),neither=sum(not any(v) for v in starts.values())),
                goals=dict(at_least_once=_rate(any(v) for v in goals.values()),
                           every_tested=_rate(all(v) for v in goals.values()),
                           repeated=_rate(all(v) for v in goals.values() if len(v)>1)),
                reached=len(reached),unobserved_after_reaching=len(reached)-len(observed),
                held_next20=_rate(observed),lost_at_end=_rate(e['lost'] for e in reached),
                any_local_ever=_rate(any(t is not None for t in e['local']['first']) for e in events),
                any_local_final=_rate(any(e['local']['last']) for e in events),
                other_run3=_rate(e['other_run3'] for e in events),full_episode_seconds=clocks)


def complete(roster,records):
    """Takes two already checked, position-indexed tables of events and full episode clocks."""
    slots = list(range(190))
    _require(len(roster)==len(slots) and set(records)=={'molmo','tbd'} and
             all(sorted(panel)==slots and all(type(i) is int for i in panel) for panel in records.values()),
             'only complete paired panels')
    _require(len({r['request'] for r in roster})==190 and len({r['start'] for r in roster})==95 and
             all(row['start']==roster[i^1]['start'] and row['goal']==('ap-br','ar-bp')[i%2]
                 for i,row in enumerate(roster)),'wrong pair structure')
    panels = {}
    for name,by_index in records.items():
        groups = defaultdict(list)
        for i,ref in enumerate(roster):
            value = by_index[i]
            _require(value['request']==ref['request'] and value['key']==ref['keys'][name], 'wrong policy or row')
            row = dict(start=ref['start'],semantic=ref['semantic'],event=value['event'],clock=value['clock'])
            for key in ('all',ref['layer'],ref['layer']+':'+ref['arena']):
                groups[key].append(row)
        panels[name] = {key:_group(items) for key,items in groups.items()}
    return panels
