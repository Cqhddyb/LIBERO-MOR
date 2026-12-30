"""Report physical options before observing a supervisor; never impute a decision or success."""
from collections import Counter

if __package__:
    from .vla_diag_rua_split_repair import GOALS, ARMS, need
else:
    from vla_diag_rua_split_repair import GOALS, ARMS, need

METRICS = ('strict','low_impact','witnessed')
STARTS = ('ready','wrong_bin','ambiguous','unconfirmed')
PATHS = ('neither','wait_only','retry_only','either')
GROUPS = ('unresolved','same_state','missing_path','other_feasible','must_switch')


def paths(initial,goal,arms):
    """Compare two choices for A only at B's *requested* destination."""
    need(initial in GOALS and goal in GOALS and set(arms)==set(ARMS) and
         len({v['start'] for v in arms.values()})==1 and arms['keep']['start'] in STARTS,
         'unmatched continuations')
    wait,retry = ('keep','regrasp_a') if initial==goal else ('reroute_b','both')
    need(all(type(arms[k][m]) is bool for k in ARMS for m in METRICS),'nonbinary outcome')
    return dict(start=arms[wait]['start'],paths={m:PATHS[int(arms[wait][m])+2*int(arms[retry][m])] for m in METRICS})


def category(pair,metric):
    a,b = pair
    if a['start'] not in STARTS[:2] or b['start'] not in STARTS[:2]:
        return 'unresolved'
    if a['start']==b['start']:
        return 'same_state'
    ready,wrong = (q['paths'][metric] for q in sorted(pair,key=lambda q:q['start']!='ready'))
    if 'neither' in (ready,wrong):
        return 'missing_path'
    return 'must_switch' if (ready,wrong)==('wait_only','retry_only') else 'other_feasible'


def summarize(tab):
    """Each reset contributes to both axes; neither axis increases the number of episodes."""
    slots = sorted({s for s,g,b in tab})
    need(slots and set(tab)=={(s,g,b) for s in slots for g in GOALS for b in GOALS},'incomplete crossed grid')
    cells = {(s,g,b):paths(b,g,a) for (s,g,b),a in tab.items()}
    axes = dict(fixed_goal=[[cells[s,g,b] for b in GOALS] for s in slots for g in GOALS],
                fixed_observation=[[cells[s,g,b] for g in GOALS] for s in slots for b in GOALS])
    def groups(pairs,m):
        counts = Counter(category(pair,m) for pair in pairs)
        return dict(pairs=len(pairs),**{k:counts[k] for k in GROUPS})
    def options(kind,m):
        counts = Counter(c['paths'][m] for c in cells.values() if c['start']==kind)
        return dict(n=sum(counts.values()),**{k:counts[k] for k in PATHS},
                    retry_gain=counts['retry_only'],retry_loss=counts['wait_only'])
    return dict(intent_positions=len(cells),second_route='requested',model_calls=0,participant_score=None,
                coverage={m:{k:options(k,m) for k in STARTS} for m in METRICS},
                pairs={k:{m:groups(pairs,m) for m in METRICS} for k,pairs in axes.items()})
