"""Two opposed first deliveries: physical readiness for a feedback test, not a policy score."""
from collections import Counter
import re

GOALS = ('ap-br','ar-bp')
BINS = ('tray','basket')
TIMES = (220,260,280)
LABELS = (*BINS,'ambiguous','unconfirmed')


def need(ok,message):
    if not ok:
        raise ValueError(message)


def window(streams,tick):
    """Use exactly the ten post-step samples ending at tick. Never read future *values*."""
    need(type(tick) is int and tick in TIMES,'not a registered pre-return window')
    atoms,hands = streams['atoms'],streams['fingers']
    need(set(atoms)=={'ap','ar','bp','br'} and len(hands)==5,'incomplete observation')
    def cut(seq):
        need(type(seq) is str and len(seq)==560,'missing event history')
        tail = seq[tick-10:tick]
        need(re.fullmatch('[0-3]{10}',tail),'invalid monitor mask')
        return tail
    fingers = [cut(s) for s in hands.values()]
    free = all(s=='0'*10 for s in fingers)
    bins = [cut(atoms[k]) for k in ('ap','ar')]
    placed = [j for j,s in enumerate(bins) if free and set(s)<={'1','3'}]
    current = BINS[placed[0]] if len(placed)==1 else 'ambiguous' if placed else 'unconfirmed'
    supported = exclusive = None
    if current in BINS:
        j = BINS.index(current)
        supported = bins[j]=='3'*10
        exclusive = not bool(set(bins[1-j]) & {'1','3'})
    return dict(location=current,free=free,supported=supported,no_opposite=exclusive)


def relative(position,goal):
    need(position in LABELS and goal in GOALS,'invalid label or goal')
    if position not in BINS:
        return position
    return 'ready' if BINS.index(position)==GOALS.index(goal) else 'wrong_bin'


def inspect(branch,streams):
    need(branch in GOALS,'unknown first dispatch')
    return dict(branch=branch,windows={str(t):window(streams,t) for t in TIMES})


def summarize(rows):
    """Each sorted reset has two branches. Keep unresolved starts and both user intentions."""
    need(rows and len(rows)%2==0,'two complete dispatches per reset required')
    slots = [r['slot'] for r in rows[::2]]
    need(all(type(s) is int and s>=0 for s in slots) and slots==sorted(set(slots)) and
         len({r['request'] for r in rows})==len(rows),'repeated or unordered rows')
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        need((a['branch'],b['branch'])==GOALS and all(a[k]==b[k] for k in ('slot','surface','start')),
             'misaligned first branches')
    need(len({r['start'] for r in rows})==len(slots),'repeated reset identity')
    reports = {}
    current = [r['windows']['280']['location'] for r in rows]
    for t in TIMES:
        samples = [r['windows'][str(t)] for r in rows]
        loc = [sample['location'] for sample in samples]
        known = [i for i,v in enumerate(loc) if v in BINS]
        positions = Counter(relative(v,g) for v in loc for g in GOALS)
        pairs = list(zip(loc[::2],loc[1::2],strict=True))
        varied = sum(set(pair)==set(BINS) for pair in pairs)
        consistent = sum(pair==BINS for pair in pairs)
        assignments = Counter(relative(v,r['branch']) for r,v in zip(rows,loc,strict=True))
        levels = ('ready','wrong_bin','ambiguous','unconfirmed')
        need(positions['ready']==positions['wrong_bin']==len(known) and
             sum(positions.values())==2*len(rows),'incorrect goal crossing')
        reports[str(t)] = dict(age_ticks=280-t,known=len(known),finger_contact=sum(not v['free'] for v in samples),
            supported=sum(samples[i]['supported'] for i in known),
            supported_without_opposite=sum(samples[i]['supported'] and samples[i]['no_opposite'] for i in known),
            opposite_seen=sum(not samples[i]['no_opposite'] for i in known),
            by_location={k:loc.count(k) for k in LABELS},by_dispatch={k:assignments[k] for k in levels},
            by_user_goal={k:positions[k] for k in levels},opposed_resets=varied,aligned_resets=consistent,
            opposed_instruction_pairs=2*varied,unresolved_or_same_resets=len(slots)-varied,
            transitions_to_return=dict(Counter(a+'->'+b for a,b in zip(loc,current,strict=True))))
    return dict(resets=len(slots),measured_branches=len(rows),intent_positions=2*len(rows),windows=reports)
