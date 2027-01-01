"""User-facing carry panel. Only host-derived states may be supplied to the judges."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
QUAL = SCRIPTS.parent/'experiments/shared/codex-475-atlas-relational-carry'
sys.path[:0] = [str(SCRIPTS),str(QUAL)]
import carry475 as ref
import audit475 as second
import report475 as reports
import vla_diag_rua_lift as lift
from carry475 import task, need, canonical, digest, read, save, source, valid

VERSION = 'atlas-carry-osc-v1'
PILOT = 'c3127858bbdfc8dce7c25cef8892c8b59f4757ae91633bc5d929c022ce0382ba'
REST = '20c6a95fbd553b66d44ea1d6c9b5564ada760bd3e896598c6d7e683d647324bb'


def inventory(studies):
    starts = []
    for study in studies.values():
        for group in study['groups']:
            if not group['eligible']:
                continue
            i = group['index']
            jobs = [task.generate(i, j)[0] for j in range(4)]
            first = jobs[0]
            starts.append(dict(id=f'475-{i:02d}', index=i, axis='carry_return', room=first['room'], items=first['items'],
                               seed=first['seed'], screen=group['screen'], requests=[j['request'] for j in jobs],
                               meanings=[j['semantic'] for j in jobs], bddl=[j['bddl'] for j in jobs],
                               ticks=task.TICKS, wall_limit_ns=task.WALL_NS))
    need(len({g['screen']['start']['reset'] for g in starts}) == len(starts) > 0 and
         len({q for g in starts for q in g['requests']}) == 4*len(starts), 'duplicate group')
    return dict(qualification={name:digest(r) for name,r in studies.items()},starts=sorted(starts,key=lambda r:r['index']))


def committed():
    need(valid(REST), 'full qualification is not yet closed')
    studies = reports.results(('pilot','rest'))
    need([digest(studies[k]) for k in ('pilot','rest')] == [PILOT,REST], 'changed controls')
    return studies


def catalog():
    return inventory(committed())


def export(cat, group, out):
    s, = lift.pairs.select(cat,[group])
    payload = []
    for role,rid in enumerate(s['requests']):
        meta,text = task.generate(s['index'],role)
        need(meta['request'] == rid and meta['bddl'] == s['bddl'][role] == lift.sha(text.encode()),'wrong BDDL')
        payload.append(text.encode())
    out.mkdir(exist_ok=False)
    for role,raw in enumerate(payload):
        with (out/f'{role}.bddl').open('xb') as f:
            f.write(raw)
    save(out/'evaluator.json',dict(catalog=digest(cat),group=s))
    return dict(group=group,catalog=digest(cat),requests=s['requests'],evaluator_only=True)


def host_pin():
    files = [Path(__file__), SCRIPTS/'vla_diag_rua_carry_runtime.py', Path(second.__file__), Path(reports.__file__),
             Path(lift.contact.__file__)]
    return digest([ref.design(),lift.host_pin(),*[source(f) for f in files]])


def freeze(cat, ids, upper, skill, config, chunk):
    need(valid(upper) and (skill is None or valid(skill)) and valid(config) and
         type(chunk) is int and 0 < chunk <= 20 and task.TICKS % chunk == 0, 'bad actor or horizon')
    actor = dict(upper=upper,skill=skill,config=config,chunk=chunk)
    selected = lift.pairs.select(cat,ids)
    jobs = [dict(quartet=s['id'],role=j,request=request,bddl=s['bddl'][j],seed=s['seed'],screen=digest(s['screen']),
                 key=digest([task.VERSION,actor,request])) for s in selected for j,request in enumerate(s['requests'])]
    need(len({r['key'] for r in jobs}) == len(jobs) == 4*len(selected) > 0, 'trial alias')
    return dict(protocol=VERSION,catalog=digest(cat),actor=actor,ids=[s['id'] for s in selected],host=host_pin(),jobs=jobs)


def check_plan(cat, plan, pin):
    need(digest(plan) == pin and canonical(freeze(cat, plan['ids'], **plan['actor'])) == canonical(plan),
         'plan or host drift')


def judge(rows, role, line):
    need(type(role) is int and role in range(4), 'unknown carry role')
    grades = [task.score(rows,j,line) for j in range(4)]
    need(grades == [second.judge(rows,j,line) for j in range(4)], 'interval disagreement')
    successful = [j for j,v in enumerate(grades) if v['strict']]
    need(len(successful) <= 1, 'conflicting goals')
    return dict(grades[role], completed=successful[0] if successful else None)


def summarize(rows):
    matrix = [[0]*5 for _ in range(4)]
    wrong, metrics = Counter(), Counter()
    groups, semantics = defaultdict(list), defaultdict(list)
    for row in rows:
        r, g = row['role'], row['grade']
        hit = g['completed']
        matrix[r][4 if hit is None else hit] += 1
        if hit is not None and hit != r:
            wrong[{1:'direction',2:'object',3:'both'}[r^hit]] += 1
        groups[row['quartet']].append(g['strict'])
        semantics[tuple(row['meaning'])].append(g['strict'])
        metrics.update({k:int(g[k]) for k in ('strict','tolerant','final20','nominal20','regrasp','lost_after_done')})
        metrics.update(tolerant_only=int(g['tolerant'] and not g['strict']),
                       nominal_but_not_strict=int(g['nominal20'] and not g['strict']),
                       grasped=int(bool(g['grips'])), first_done=int(g['first_done'] is not None),
                       high_loss=int(bool(g['high_loss_ticks'])), other_touch=int(bool(g['other_ticks'])),
                       outside=int(bool(g['outside_ticks'])))
        for name in ('lifted','held','back','low'):
            metrics[name] += int(any(x[name] is not None for x in g['grips']))
    need(all(len(x)==4 for x in groups.values()), 'not a quartet')
    handbacks = [h for r in rows for h in r['handbacks']]
    takeovers = [h for h in handbacks if h['next']=='direct']
    loaded = [h for h in takeovers if h['loaded']]
    return dict(requests=len(rows),quartets=len(groups),all_four=sum(all(x) for x in groups.values()),
                meanings=len(semantics),meanings_any=sum(any(x) for x in semantics.values()),
                meanings_all=sum(all(x) for x in semantics.values()),matrix=matrix,wrong_instruction=dict(wrong),
                episodes=dict(metrics),returned=len(handbacks),next_direct=len(takeovers),loaded_takeovers=len(loaded),
                not_loaded_next=sum(h['no_longer_loaded_next'] for h in loaded))


def verify(cat, plan, pin, ev, seal):
    check_plan(cat,plan,pin)
    need(digest(ev)==seal and set(ev)=={'plan','units'} and ev['plan']==pin and
         type(ev['units']) is list and len(ev['units'])==len(plan['jobs']), 'wrong or missing evidence')
    starts = {s['id']:s for s in cat['starts']}
    rows, total = [], Counter()
    for job,u in zip(plan['jobs'],ev['units'],strict=True):
        need(set(u)=={'record','trace','first','blocks','attested'}, 'bad fields')
        s = starts[job['quartet']]
        record, trace, first = u['record'],u['trace'],u['first']
        need(lift.view.verify(first,job['key'],job['screen'],digest(first))['admitted'] and
             first['reference']==lift.view.project(s['screen'])==first['observed'], 'unmatched first view')
        t = lift.contact.audit(s,plan['actor'],job,record,trace)
        need(u['attested']==digest([trace['replayed'],u['blocks']]), 'unverified channels')
        for b,extra in zip(trace['blocks'],u['blocks'],strict=True):
            need(set(extra)=={'applied','axes','grip','state','contacts'} and all(map(valid,extra.values())) and
                 b['applied']==extra['applied'], 'lost or altered channels')
        total.update(t)
        signals,role = record['signals'],job['role']
        rows.append(dict(quartet=s['id'],role=role,meaning=s['meanings'][role],transport=t,
                         grade=judge(signals,role,s['screen']['start']['line_um']),
                         handbacks=lift.transitions(signals,role,trace['blocks'],plan['actor']['chunk'])))
    return dict(protocol=VERSION,pin=pin,seal=seal,certified=False,card=summarize(rows),transport=dict(total),rows=rows)


def example():
    studies = committed()
    summary = reports.report(studies)
    return dict(panel='carry',example=True,protocol=VERSION,qualification_not_policy=True,certified=False,
                catalog=digest(inventory(studies)),summary=digest(summary),outcomes=summary)


def example_text(doc):
    s = doc['outcomes']
    return (f"Carry qualification only | {len(s['eligible'])} admitted starts, {s['requests']} requests. "
            f"{s['physical']} actual controls and {s['replays']} independent replay receipts.\n"
            f"Executed rows: {', '.join(s['arms'])}; columns: the four active instructions.\n"
            f"Strict: {s['strict']}\nNominal terminal count by row: {s['nominal']}. No policy score.")
