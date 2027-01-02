"""Exact recovery clock. Four starts, 16 requests, two loss levels, no interpolation."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plan484 as reg
from plan484 import old, base, canonical, digest, read, need, valid
import read483 as sparse
from read483 import age
from outcomes483 import paired
from vla_diag_rua_recovery_clock import classify, opportunities, CATEGORIES, PERIOD_NS

DESIGN = '1a498f10a53c97a9178d5f63799fb70a3ae0369749a8bf3aca8116123522efe5'
PHYSICAL = 'f313e7335c43c257d7c548cf9bceb409a686e98790ba715178089609b643b56c'
EARLIER = '17790005ddea352b636031d72604eb9083f1674da885d233a10bd4eccd94b5d9'
SLOTS = tuple(range(9))
POINTS = [(start, role, lost) for start in (1,6,8,15) for role in range(4) for lost in (2,9)]


def load():
    inputs = reg.prior()
    (original, groups, table), prior, measured = inputs
    plan = read(HERE/'plan.json')
    new = base.parent.ref.read(HERE/'physical.json.gz')
    need(digest(plan) == DESIGN and reg.check_table(plan, new, inputs) == PHYSICAL, 'clock drift')
    panel = []
    for n, (start, role, lost) in enumerate(POINTS):
        control = original['jobs'][2*n]
        need((control['index'], control['role'], control['lost']) == (start,role,lost), 'point order changed')
        quiet, full = table['units'][2*n:2*n+2]
        cells = {8:quiet, 0:full}
        for design, record, delays in [(prior, measured, old.DELAYS), (plan, new, reg.SLOTS)]:
            for i, d in enumerate(delays, start=n*len(delays)):
                job = design['jobs'][i]
                need(d not in cells and (job['pair'], job['proof']['lag']) == (n,d), 'wrong sibling')
                cells[d] = record['units'][i]
        line = groups[start]['screens'][0]['start']['line_um']
        panel.append(tuple(sparse.endpoint(cells[d], role, line) for d in SLOTS))
    need(len({e.commands for point in panel for e in point}) == 288, 'duplicate or missing path')
    times = {k:sum(row[k] for row in new['units']) for k in ('wall_ns','camera_ns','replay_ns')}
    return panel, times


def profile(panel, choices, waits, *, trace=False):
    """Exactly one outcome per point; separate response-time opportunity from selection."""
    need(len(panel) == len(choices) == len(waits) == 32 and all(len(row) == 9 for row in panel), 'partial panel')
    decisions = [classify([e.strict for e in row], pick, t)
                 for row, pick, t in zip(panel, choices, waits, strict=True)]
    actual = [row[r['applied_slot']] for row, r in zip(panel, decisions)]
    passes = [e.strict for e in actual]
    fallback = [row[-1].strict for row in panel]
    visible = [r['available_patch'] for r in decisions]
    counts = {name:sum(r['reason'] == name for r in decisions) for name in CATEGORIES}
    ceiling = sum(a or b for a, b in zip(fallback, visible))
    need(sum(counts.values()) == 32 and counts['passed'] == sum(passes) and
         ceiling == sum(passes)+counts['harmful_edit']+counts['missed_rescue'], 'unexplained failure')
    diagnosis = dict(reasons=counts, reachable=ceiling,
                     rescues_available=sum(b and not a for a,b in zip(fallback, visible)),
                     at_risk=sum(a and not b for a,b in zip(fallback, visible)),
                     lost_while_authorized=sum(r['reason']=='lost_opportunity' and r['remaining']>0 for r in decisions),
                     lost_after_expiry=sum(r['reason']=='lost_opportunity' and not r['remaining'] for r in decisions),
                     writes_without_flip=sum(r['would_write'] and r['fallback']==r['selected'] for r in decisions),
                     fixed_edit_vs_immediate=paired([row[0].strict for row in panel], visible))
    if trace:
        diagnosis['points'] = [dict(index=i, lag=r['lag'], remaining=r['remaining'],
                                    applied_slot=r['applied_slot'], reason=r['reason'])
                               for i,r in enumerate(decisions)]
    return dict(n=32, patches_requested=sum(choices), has_authority=sum(r['remaining']>0 for r in decisions),
                would_write=sum(r['would_write'] for r in decisions), missing_indices=[],
                strict_bounds=[sum(passes)]*2, strict=paired(fallback, passes),
                tolerant=sum(e.tolerant for e in actual), nominal20=sum(e.nominal20 for e in actual),
                by_loss=[sum(passes[::2]),sum(passes[1::2])],
                requests_both=sum(a and b for a,b in zip(passes[::2],passes[1::2])),
                changed_commands=sum(row[-1].commands != e.commands for row,e in zip(panel, actual)),
                changed_states=sum(row[-1].states != e.states for row,e in zip(panel, actual)), diagnosis=diagnosis)


def schedule(panel, choices):
    return {str(d):profile(panel, choices, [d*PERIOD_NS]*32) for d in SLOTS}


def answer_card(panel, answers):
    need(set(answers) == {(i, p) for i in range(32) for p in (True,False)}, 'missing answer')
    card = {}
    for positive, label in age.base.POLARITY.items():
        replies = [answers[i, positive] for i in range(32)]
        choices = [age.card.choose(r['value'], positive) for r in replies]
        waits = [r['wait_ns'] for r in replies]
        need(all(type(t) is int and 0 < t < 120_000_000_000 for t in waits), 'invalid round trip')
        charged = list(map(old.budget.elapsed_ticks, waits))
        card[label] = dict(hypothetical=schedule(panel, choices), observed_wait=profile(panel, choices, waits, trace=True),
                           min_lag=min(charged), max_lag=max(charged), total_wait_ns=sum(waits))
    return card


def strata(panel, d, parity):
    rows = panel[parity::2]
    selected = [r[d] for r in rows]
    def span(values):
        return [min(values), max(values)]
    return dict(strict=paired([r[8].strict for r in rows], [e.strict for e in selected]),
                tolerant=sum(e.tolerant for e in selected), nominal20=sum(e.nominal20 for e in selected),
                forward_um=span([e.forward_um for e in selected]),
                longest_dwell=span([e.longest_dwell for e in selected]),
                held20=sum(e.longest_dwell >= 20 for e in selected))


def metadata(actor):
    return dict(panel='recovery-clock', actor=actor, original=old.EVIDENCE, sparse=reg.MEASURED, plan=DESIGN,
                physical=PHYSICAL, fresh_questions=age.FRESH, starts=4, requests=16, handoffs=32,
                existing=160, additional=128, lags=list(SLOTS), certified=False, online_score=None, hz=20)


def preserve(doc):
    """On overlapping slots every pre-existing count must be exactly reproducible."""
    earlier = read(reg.SPARSE/'report.json')
    need(digest(earlier) == EARLIER, 'changed sparse report')
    pairs = [(doc['policies'][k], row) for k, row in earlier['policies'].items()]
    pairs += [(doc['model'][k]['hypothetical'], row['hypothetical']) for k,row in earlier['model'].items()]
    for current, original in pairs:
        for d, row in original.items():
            need(canonical(row) == canonical({k:v for k,v in current[d].items() if k!='diagnosis'}), 'changed counts')
    for d, group in earlier['by_loss'].items():
        need(canonical(group) == canonical(doc['by_loss'][d]), 'changed stratum')


def example():
    panel, times = load()
    need(digest(age.example()) == sparse.CAMERA, 'observation history changed')
    _, jobs, original, answers = age.registered()
    refs, _ = age.check_views(jobs)
    tool, _ = age.decisions(refs, original, read(age.HERE/'readings.json'))
    need([(r['start'],r['role'],r['lost']) for r in original] == POINTS, 'answer order changed')
    controls = dict(always=[True]*32, silent=[False]*32, privileged=[not r['progress']['reached'] for r in original],
                    rgb_fresh=tool['fresh'], rgb_old=tool['old'])
    points = [dict(start=start, role=role, lost=lost, **opportunities([e.strict for e in row]))
              for (start,role,lost),row in zip(POINTS,panel,strict=True)]
    by_loss = {str(d):{str(loss):strata(panel,d,i) for i,loss in enumerate((2,9))} for d in SLOTS}
    doc = dict(metadata(age.q.ACTOR), camera=sparse.CAMERA, physical_clocks=times, model=answer_card(panel, answers),
               policies={k:schedule(panel,choices) for k,choices in controls.items()}, by_loss=by_loss, points=points)
    preserve(doc)
    return doc


def external(ledger, actor, seal):
    need(valid(actor) and actor != age.q.ACTOR and digest(ledger) == seal, 'expected separately sealed submission')
    age.base.external(ledger, actor, age.FRESH, old.EVIDENCE)
    _, jobs, _, _ = age.panel.controls()
    answers = {(j['pair'],j['positive']):r for j,r in zip(jobs, ledger['answers'], strict=True)}
    panel, _ = load()
    return dict(metadata(actor), input=seal, model=answer_card(panel, answers))


def text_card(doc):
    lines = ['4 starts, 16 requests, 32 hand-backs. 20 Hz. Offline lookup, not a live score.',
             'Lag = ceil(wait / 50 ms); 0 is ideal. More than 350 ms: no patch.']
    if 'policies' in doc:
        lines.append('Lag | ticks left | always /32 | rescue | harm | both losses /16 | reachable /32 | RGB new / old')
        for lag in SLOTS:
            part = doc['policies']['always'][str(lag)]
            scores = part['strict']
            new, old_view = [doc['policies'][k][str(lag)]['strict']['hits'] for k in ('rgb_fresh','rgb_old')]
            lines.append(f"{lag:3d} | {8-lag:10d} | {scores['hits']:10d} | {scores['rescue']:6d} | {scores['harm']:4d} | "
                         f"{part['requests_both']:15d} | {part['diagnosis']['reachable']:13d} | {new:7d} / {old_view}")
    for label, model in doc['model'].items():
        obs = model['observed_wait']
        q = obs['diagnosis']
        r = q['reasons']
        lines.append(f"{label}: {model['min_lag']}..{model['max_lag']} ticks, writable {obs['has_authority']}/32, "
                     f"would write {obs['would_write']}/32, strict {r['passed']}/32. Failures: missed rescue "
                     f"{r['missed_rescue']}, harmful edit {r['harmful_edit']}, lost opportunity {r['lost_opportunity']} "
                     f"({q['lost_after_expiry']} expired), neither immediate nor now {r['neither_immediate_nor_now']}.")
    return '\n'.join(lines)


if __name__ == '__main__':
    result = example()
    need(canonical(result) == canonical(read(HERE/'report.json')), 'changed report')
    print(text_card(result))
    print('report', digest(result))
