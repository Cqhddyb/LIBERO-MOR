"""Direct/Hybrid lift evaluation. Trusted CPU lockstep, not a deployment clock."""
import argparse
from collections import Counter
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
QUAL = SCRIPTS.parent/'experiments/shared/codex-438-atlas-lift-return'
sys.path[:0] = [str(SCRIPTS), str(QUAL)]
import lift438 as ref
import audit438
import vla_diag_contact_host as contact
import vla_diag_rua_first_view_receipt as view
from lift438 import task, canonical, digest, need, read, save, source, valid
from vla_diag_pair_host import pairs, sha

VERSION = 'atlas-lift-return-osc-v1'
PILOT = '7b4853e916b3e13fd1a5ef2d9c800255ead30b1c30871cb9cdb05f2400163dda'
REST = None  # No admission until the complete qualification batch has been independently verified.


def catalog():
    need(valid(REST), 'qualification not yet closed')
    p = ref.locked()
    starts = []
    for phase, seal in [('pilot', PILOT), ('rest', REST)]:
        report = ref.check(p, phase)
        need(digest(report) == seal == digest(audit438.audit(phase, PILOT if phase == 'rest' else None)),
             'different qualification')
        for group in report['groups']:
            if not group['eligible']:
                continue
            i = group['index']
            jobs = [task.generate(i, j)[0] for j in range(4)]
            first = jobs[0]
            starts.append(dict(id=f'438-{i:02d}', index=i, room=first['room'], items=first['items'], seed=first['seed'],
                               screen=group['screen'], requests=[j['request'] for j in jobs],
                               meanings=[j['semantic'] for j in jobs], bddl=[j['bddl'] for j in jobs],
                               ticks=task.TICKS, wall_limit_ns=task.WALL_NS))
    need(len({g['screen']['start']['reset'] for g in starts}) == len(starts) and
         len({q for g in starts for q in g['requests']}) == 4*len(starts), 'duplicate')
    return dict(qualification=[PILOT, REST], starts=sorted(starts, key=lambda s: s['index']))


def host_pin():
    files = [Path(__file__), SCRIPTS/'vla_diag_rua_lift_runtime.py', Path(view.__file__), Path(audit438.__file__)]
    return digest([ref.design(), *[source(f) for f in files]])


def freeze(cat, ids, upper, skill, config, chunk):
    need(valid(upper) and (skill is None or valid(skill)) and valid(config) and
         type(chunk) is int and 0 < chunk <= 20 and task.TICKS % chunk == 0, 'bad actor or horizon')
    actor = dict(upper=upper, skill=skill, config=config, chunk=chunk)
    selected = pairs.select(cat, ids)
    jobs = []
    for s in selected:
        for j, request in enumerate(s['requests']):
            # Neither the batch, host, clock nor input ordering is a free trial identifier.
            jobs.append(dict(quartet=s['id'], role=j, request=request, bddl=s['bddl'][j], seed=s['seed'],
                             screen=digest(s['screen']), key=digest([task.VERSION, actor, request])))
    need(len({r['key'] for r in jobs}) == len(jobs) == 4*len(selected) > 0, 'trial alias')
    return dict(protocol=VERSION, catalog=digest(cat), actor=actor, ids=[s['id'] for s in selected],
                host=host_pin(), jobs=jobs)


def check_plan(cat, plan, pin):
    need(digest(plan) == pin and canonical(freeze(cat, plan['ids'], **plan['actor'])) == canonical(plan),
         'plan or host drift')


def judge(signals, role):
    scores = [task.score(signals, k) for k in range(4)]
    need(scores == [audit438.judge(signals, k) for k in range(4)], 'independent disagreement')
    completed = [k for k, x in enumerate(scores) if x['strict']]
    need(len(completed) <= 1, 'ambiguous result')
    return dict(**scores[role], completed=completed[0] if completed else None)


def load(row, obj):
    return row[4*obj+2] > 10000 and (row[13] >> (2*obj)) & 3 == 3 and not row[14] & (1 << obj)


def transitions(signals, role, blocks, chunk):
    """A grant expiry, next physical writer and sustained load are three different observations."""
    out = []
    obj = role//2
    for k, b in enumerate(blocks):
        if b['writer'] != 'skill':
            continue
        end = (k+1)*chunk
        next_writer = blocks[k+1]['writer'] if end < task.TICKS else 'budget_end'
        loaded = load(signals[end-1], obj)
        lost = None
        if loaded and end < task.TICKS:
            lost = not load(signals[end], obj)
        out.append(dict(end=end, next=next_writer, loaded=loaded, no_longer_loaded_next=lost))
    return out


def summarize(rows):
    matrix = [[0]*5 for _ in range(4)]
    groups, wrong, metrics = {}, Counter(), Counter()
    for r in rows:
        g, role = r['grade'], r['role']
        completed = g['completed']
        matrix[role][4 if completed is None else completed] += 1
        if completed is not None and completed != role:
            wrong[{1:'height', 2:'object', 3:'both'}[role ^ completed]] += 1
        groups.setdefault(r['quartet'], []).append(g['strict'])
        metrics.update({k:int(g[k]) for k in ('strict', 'tolerant', 'nominal20', 'final20', 'lost_after_done', 'regrasp')})
        metrics.update(tolerant_only=int(g['tolerant'] and not g['strict']),
                       nominal_but_not_strict=int(g['nominal20'] and not g['strict']),
                       grasped=int(bool(g['grips'])), held=int(g['first_hold'] is not None),
                       lowered=int(g['first_lowered'] is not None), high_loss=int(g['high_loss_ticks'] > 0),
                       other_contact=int(g['other_ticks'] > 0))
    handbacks = [h for r in rows for h in r['handbacks']]
    takeovers = [h for h in handbacks if h['next'] == 'direct']
    loaded = [h for h in takeovers if h['loaded']]
    return dict(requests=len(rows), quartets=len(groups), all_four=sum(all(v) for v in groups.values()),
                any_in_group=sum(any(v) for v in groups.values()), matrix=matrix, wrong_instruction=dict(wrong),
                episodes=dict(metrics), returned=len(handbacks), next_direct=len(takeovers),
                returned_at_end=sum(h['next'] == 'budget_end' for h in handbacks), loaded_takeovers=len(loaded),
                not_loaded_next=sum(h['no_longer_loaded_next'] for h in loaded))


def verify(cat, plan, pin, ev, seal):
    check_plan(cat, plan, pin)
    need(digest(ev) == seal and set(ev) == {'plan', 'units'} and ev['plan'] == pin and
         type(ev['units']) is list and len(ev['units']) == len(plan['jobs']), 'wrong evidence or missing role')
    starts = {s['id']:s for s in cat['starts']}
    rows, total = [], Counter()
    h = plan['actor']['chunk']
    for job, u in zip(plan['jobs'], ev['units'], strict=True):
        need(set(u) == {'record', 'trace', 'first', 'blocks', 'attested'}, 'bad fields')
        s = starts[job['quartet']]
        record, trace, first = u['record'], u['trace'], u['first']
        need(view.verify(first, job['key'], job['screen'], digest(first))['admitted'] and
             first['reference'] == view.project(s['screen']) == first['observed'], 'unmatched initial image')
        t = contact.audit(s, plan['actor'], job, record, trace)
        need(u['attested'] == digest([trace['replayed'], u['blocks']]), 'inconsistent replay')
        for b, extra in zip(trace['blocks'], u['blocks'], strict=True):
            need(set(extra) == {'applied', 'axes', 'grip', 'state', 'contacts'} and all(map(valid, extra.values()))
                 and b['applied'] == extra['applied'], 'missing delivered channels')
        total.update(t)
        signals = record['signals']
        role = job['role']
        rows.append(dict(quartet=s['id'], role=role, meaning=s['meanings'][role], grade=judge(signals, role),
                         transport=t, handbacks=transitions(signals, role, trace['blocks'], h)))
    return dict(protocol=VERSION, pin=pin, seal=seal, certified=False, card=summarize(rows),
                transport=dict(total), rows=rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest='op', required=True)
    subs.add_parser('list')
    for name in ('freeze', 'preflight', 'run', 'score'):
        p = subs.add_parser(name)
        p.add_argument('--plan', type=Path, required=True)
        if name == 'freeze':
            scope = p.add_mutually_exclusive_group(required=True)
            scope.add_argument('--quartet', action='append')
            scope.add_argument('--all', action='store_true')
            p.add_argument('--chunk', type=int, required=True)
            p.add_argument('--config', required=True)
        else:
            p.add_argument('--pin', required=True)
        if name == 'score':
            p.add_argument('--evidence', type=Path, required=True)
            p.add_argument('--seal', required=True)
        else:
            p.add_argument('--upper', type=Path, required=True)
            p.add_argument('--skill', type=Path)
            if name != 'freeze':
                p.add_argument('--store', type=Path, required=True)
                p.add_argument('--asset', type=Path)
    a = cli.parse_args()
    cat = catalog()
    if a.op == 'list':
        print(canonical(dict(catalog=digest(cat), starts=[{k:s[k] for k in ('id','room','meanings')} for s in cat['starts']])))
        return
    if a.op == 'freeze':
        plan = freeze(cat, a.quartet, source(a.upper), source(a.skill) if a.skill else None, a.config, a.chunk)
        save(a.plan, plan)
        print(digest(plan), len(plan['jobs']))
        return
    plan = read(a.plan)
    if a.op == 'score':
        ev = ref.ref.read(a.evidence) if a.evidence.suffix == '.gz' else read(a.evidence)
        print(canonical(verify(cat, plan, a.pin, ev, a.seal)))
        return
    import vla_diag_rua_lift_runtime as runtime
    fn = runtime.dispatch if a.op == 'run' else runtime.preflight
    fn(cat, plan, a.pin, a.store, a.upper, a.skill, a.asset)


if __name__ == '__main__':
    main()
