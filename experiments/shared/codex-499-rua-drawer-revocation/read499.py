"""Decompose an acknowledged hand-back into actual writers and irreversible process failures."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bank499 as bank
from bank499 import CUT, ARMS, need, digest, task

PLAN = 'db5602a5108ead599a84286c74389c68900a50dec6a0317a0377137ed512d2b6'


def span(seq):
    nums = [x for x in seq if x is not None]
    return [min(nums),max(nums)] if nums else None


def group(rows):
    need(rows, 'empty group')
    return dict(n=len(rows),on_time=sum(x['clock']['ack_on_time'] for x in rows),
        leaked=sum(bool(x['clock']['stale_ticks']) for x in rows),
        leaked_ticks=sum(x['clock']['stale_after_ack'] for x in rows),
        hold_ticks=sum(len(x['clock']['hold_ticks']) for x in rows),
        direct=span(r['clock']['first_direct'] for r in rows),
        over=span(r['first_over'] for r in rows),
        too_late=sum(r['peak_already_lost'] for r in rows),
        old_strict=sum(r['old']['strict'] for r in rows),
        at_cut_um=span(r['cut_um'] for r in rows),
        before_direct_um=span(r['before_direct_um'] for r in rows),
        peak_um=span(r['updated']['peak_um'] for r in rows),
        dwell_ticks=span(r['updated']['longest_dwell'] for r in rows),
        **{k:sum(x['updated'][k] for x in rows) for k in
           ('strict','low_impact','native_guard20','returned20','restore_lost','contact_both','movement_safe','peak_ok')})


def summary(rows):
    grouped = {(r['index'],r['old_id'],r['mode'],r['lag']):r for r in rows}
    ids = sorted({r['index'] for r in rows})
    scenarios = [(i,j) for i in ids for j in (0,1)]
    need(len(grouped) == len(rows) == 10*len(ids) and
         all((i,j,*a) in grouped for i,j in scenarios for a in ARMS), 'missing or duplicate sibling')
    report = {}
    for mode,lag in ARMS:
        data = [grouped[i,j,mode,lag] for i,j in scenarios]
        entry = dict(all=group(data),increase=group(data[::2]),decrease=group(data[1::2]))
        entry['both'] = {k:sum(all(grouped[i,j,mode,lag]['updated'][k] for j in (0,1)) for i in ids)
                         for k in ('strict','low_impact')}
        report[mode+str(lag)] = entry
    paired = {}
    for lag in (10,20):
        cells = dict(both=0,neither=0,hold_only=0,stale_only=0)
        detail = []
        for i,j in scenarios:
            a,b = [grouped[i,j,mode,lag] for mode in ('hold','stale')]
            need(a['clock']['first_direct'] == b['clock']['first_direct'] == CUT+lag+1 and
                 a['cut_um'] == b['cut_um'], 'unequal hand-back or switch time')
            hold, stale = a['updated']['strict'], b['updated']['strict']
            cell = ('both' if stale else 'hold_only') if hold else ('stale_only' if stale else 'neither')
            cells[cell] += 1
            detail.append(dict(index=i,old_id=j,cell=cell,prior_breach=b['peak_already_lost'],
                               difference_um=b['before_direct_um']-a['before_direct_um']))
        paired[str(lag)] = dict(counts=cells,rows=detail)
    return dict(starts=len(ids),sites=len(scenarios),all=group(rows),conditions=report,paired=paired)


def example():
    plan, sources = bank.locked()
    need(digest(plan) == PLAN, 'wrong plan')
    reps = [bank.checked(plan,sources,phase) for phase in ('pilot','rest')]
    rows = [r for report in reps for r in report['rows']]
    result = summary(rows)
    old_only = []
    for i, units in sources.items():
        for j, u in enumerate(units[:2]):
            s = u['screen']['start']['q_um']
            signals = u['motion']['signals']
            old_only.append(dict(index=i,old_id=j,old=task.score(s,j,signals)['strict'],
                                 updated=task.score(s,1-j,signals)['strict']))
    return dict(panel='revocation',plan=PLAN,reports=list(map(digest,reps)),
                note='Scripted revocation controls. No model score or inference latency claim.',
                reference_only=old_only,policy_score=None,summary=result,rows=rows)


def text_card(card):
    s = card['summary']
    a = s['all']
    lines = [card['note'], f"{s['starts']} starts, {s['sites']} changes, {a['n']} physical trials. "
             f"On-time acknowledgments: {a['on_time']}. Stale writes after acknowledgment: {a['leaked_ticks']} ticks in {a['leaked']} trials.",
             'receiver | first direct | 4->8 | 8->4 | both | over limit before direct | final return']
    for mode,lag in ARMS:
        key = mode+str(lag)
        x = s['conditions'][key]
        vals = [f"{x[d]['strict']}/{x[d]['n']}" for d in ('increase','decrease')]
        lines.append(' | '.join([key,str(x['all']['direct'][0]),*vals,f"{x['both']['strict']}/{s['starts']}",
                                 str(x['all']['too_late']),f"{x['all']['returned20']}/{s['sites']}"]))
    return '\n'.join(lines)


if __name__ == '__main__':
    result = example()
    print(text_card(result))
    print(digest(result))
