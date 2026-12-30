"""Exchange only which user intent triggers a retry. Do not exchange images, trajectories or B."""
from collections import Counter,defaultdict
from itertools import product


def need(ok,message):
    if not ok:
        raise ValueError(message)


def distribution(fixed,choices):
    """Equal weight per complete assignment, not per distinct score. No hypothesis test."""
    need(type(fixed) is int and fixed>=0 and all(len(c)==2 and all(type(x) is int and x>=0 for x in c)
         for c in choices),'non-count total')
    if not choices:
        return None
    hist = Counter({fixed:1})
    for pair in choices:
        next_hist = Counter()
        for score,n in hist.items():
            for value in pair:
                next_hist[score+value] += n
        hist = next_hist
    n = 2**len(choices)
    original,swap = [fixed+sum(c[j] for c in choices) for j in (0,1)]
    need(sum(hist.values())==n and 2*sum(k*v for k,v in hist.items())==(original+swap)*n and
         hist[original] and hist[swap],'incomplete assignment count')
    return dict(bits=len(choices),assignments=n,mean=(original+swap)/2,strictly_higher=sum(v for k,v in hist.items()
                if k>original),tied=hist[original],at_least=sum(v for k,v in hist.items() if k>=original),
                histogram={str(k):v for k,v in sorted(hist.items())})


def half_check(fixed,choices,hist):
    """Independent meet-in-the-middle count of the full finite sensitivity grid."""
    if not choices:
        need(hist is None,'no variable assignments')
        return
    need(len(choices)<=24,'enumeration bound exceeded')
    half = len(choices)//2
    def sums(group):
        return Counter(map(sum,product(*group)))
    left,right = sums(choices[:half]),sums(choices[half:])
    expected = Counter()
    for a,na in left.items():
        for b,nb in right.items():
            expected[str(fixed+a+b)] += na*nb
    need(expected==hist['histogram'],'different assignment frequencies')


def bind(records,scenes):
    """Records indexed by (reset, user goal, initial skill). Use both directions of the same reset."""
    goals = ('ap-br','ar-bp')
    need(records and set(records)=={(k,g,b) for k in scenes for g in goals for b in goals},'incomplete grid')
    rules,seen,texts,prior = {},{},{},set()
    for (slot,g,b),r in records.items():
        surface,pair = scenes[slot]
        need(type(pair) is tuple and len(pair)==2 and pair[0]!=pair[1] and type(surface) is str and surface and
             r['choice'] in ('retry','wait') and type(r['seen']) is bool,'invalid grouping or decision')
        need(seen.setdefault(pair,r['seen'])==r['seen'],'mixed seen status within object pair')
        need(rules.setdefault((pair,g),(r['text'],r['choice']))==(r['text'],r['choice']) and
             texts.setdefault(r['text'],(pair,g))==(pair,g),'text or action varies with context')
        need(r['outcomes']['text']==r['outcomes'][r['choice']],'unmatched original decision')
    crossed = []
    for slot,(surface,pair) in sorted(scenes.items()):
        need((surface,pair) not in prior,'repeated scene')
        prior.add((surface,pair))
        for b in goals:
            old,new = [],[]
            for g,opp in (goals,goals[::-1]):
                r = records[slot,g,b]
                old.append(r['choice'])
                new.append(rules[pair,opp][1])
                # The response is scored only on this recipient's own paths at this recipient's requested B.
                crossed.append(dict(slot=slot,goal=g,initial=b,surface=surface,pair=pair,choice=old[-1],other=new[-1],
                                    before=r['outcomes'][old[-1]],after=r['outcomes'][new[-1]]))
            need(sorted(old)==sorted(new),'unequal retry counts within a fixed first delivery')
    return crossed


def count(rows,metric):
    need(rows,'empty slice')
    starts,objects = defaultdict(list),defaultdict(list)
    for r in rows:
        need(all(type(r[v][metric]) is bool for v in ('before','after')),'missing physical outcome')
        starts[r['slot'],r['goal']].append(r)
        objects[r['pair']].append(r)
    need(all(len(group)==2 and len({r['initial'] for r in group})==2 for group in starts.values()),
         'unmatched first deliveries')
    def hits(group):
        return tuple(all(r[k][metric] for r in group) for k in ('before','after'))
    def turnover(pairs):
        return dict(n=len(pairs),original=sum(x for x,y in pairs),exchanged=sum(y for x,y in pairs),
                    gain=sum(y and not x for x,y in pairs),loss=sum(x and not y for x,y in pairs))
    result = dict(positions=turnover([hits([r]) for r in rows]),both=turnover([hits(v) for v in starts.values()]))
    bits = []
    for pair,group in sorted(objects.items()):
        change = {r['choice']!=r['other'] for r in group}
        need(len(change)==1,'inconsistent exchange bit')
        if True in change:
            both = [v for v in starts.values() if v[0]['pair']==pair]
            bits.append(dict(positions=turnover([hits([r]) for r in group]),both=turnover([hits(v) for v in both])))
    for label,t in result.items():
        pairs = [(v[label]['original'],v[label]['exchanged']) for v in bits]
        fixed = t['original']-sum(x for x,y in pairs)
        need(fixed+sum(y for x,y in pairs)==t['exchanged'] and t['original']+t['gain']==t['exchanged']+t['loss'],
             'exchange does not reconcile')
        t['allocation'] = distribution(fixed,pairs)
        half_check(fixed,pairs,t['allocation'])
    return result


def report(rows,metrics):
    def group(items):
        retry = sum(r['choice']=='retry' for r in items)
        need(retry==sum(r['other']=='retry' for r in items),'wrong retry budget')
        return dict(resets=len(items)//4,object_pairs=len({r['pair'] for r in items}),retries=retry,
                    changed_positions=sum(r['choice']!=r['other'] for r in items),
                    outcomes={m:count(items,m) for m in metrics})
    surfaces = sorted({r['surface'] for r in rows})
    need(len(surfaces)>1,'need multiple surfaces')
    return dict(all=group(rows),by_surface={k:group([r for r in rows if r['surface']==k]) for k in surfaces},
                without_surface={k:group([r for r in rows if r['surface']!=k]) for k in surfaces})
