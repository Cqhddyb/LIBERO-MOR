"""Adapt only the fully closed native 374 ledger. Never issue or replay an episode."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-374-rua-visual-triad')]
import read374 as live
import vla_diag_rua_triad_card as card
from read374 import enc, need, pin

PRIOR = 'aa96b6fab6493da8e871c2cdc584d056ea724e804d86fc5840bd37ddccff7c39'


def project():
    need(not (live.HERE/'release.json').exists() and live.lock() == PRIOR, 'not closed or plan changed')
    plan = card.manifest(PRIOR, original=live)
    trials, pins = [], {}
    for name, ids in live.PHASES.items():
        doc = live.verify(name)
        pins[name] = pin(doc)
        for r, (i, j, mode) in zip(doc['records'], live.ordered(ids), strict=True):
            d, s = r['brain'], r['skill']
            _, delta = live.splice(d, s, 0)
            costs = r['clock']+[d['compute_ns'], s['compute_ns'], r['replay_ns']]
            trials.append(dict(mode=mode, policy=PRIOR, request=live.task.generate(i,j)[0]['request'],
                               front=r['front'], reads=r['reads'], x=r['x'], packets=[d['packet'],s['packet']],
                               offers=[d['commands'],s['commands']], slots=[d['head']%4,s['head']%4], delta=delta,
                               requested=d['margin'] < 2, owners=r['owner'], clock=dict(zip(card.CLOCK,costs,strict=True)),
                               z=r['z'], chain=r['chain'], motion=r['motion'], replay=r['replay']))
    need(enc(pins) == enc(live.read(HERE/'closed.json')), 'phase commitments differ')
    return dict(plan=plan, trials=trials), pins, live


def compare(rows):
    """Cross-check order, outcomes, contact, selection, delegation and costs, not just totals."""
    fields = ('strict','low_impact','swapped','touched','protected','relation','released','first_strict',
              'first_target','lost','writer_ticks','reason','contact_before_return','matched')
    offset = 0
    for name, ids in live.PHASES.items():
        records = live.verify(name)['records']
        for triad in live.aggregate(records, ids)[1]:
            row = rows[offset]
            for mode, result in zip(card.MODES, triad, strict=True):
                v = row['modes'][mode]
                need(all(row[k] == result[k] for k in ('index','role','surface','target','requested')) and
                     result['side'] == mode and v['selected'] == result['selected'] % 4 and
                     row['truth'] == result['truth'] % 4 and all(enc(v[k]) == enc(result[k]) for k in fields),
                     'independent decision drift')
                clock = v['clock']
                need([clock[k] for k in (*card.CLOCK[:5], 'replay')] == [result[k+'_ns'] for k in
                     ('control','capture','brain_wait','skill_wait','execution','replay')], 'cost drift')
                if mode != 'direct':
                    delta = row['pairs'][card.pair_name('direct', mode)]
                    need(bool(delta['changed_ticks']) == result['changed_from_direct'] and
                         delta['first_change'] == result['first_change'], 'different initial divergence')
            offset += 1
    need(offset == len(rows) == 32, 'missing pair')
