"""Offline, standard-library regrade of 438 native VLA quartets, with no policy access."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT/'scripts')]
import vla_diag_rua_lift as host
import vla_diag_lift_native as run
from vla_diag_rua_lift import need, read, save, source, digest, canonical, task, view, valid, sha

MODELS = ('molmo','tbd')
PHASES = dict(pilot=[0], rest=list(range(1,16)))
PROFILES = HERE.parent/'codex-245-atlas-native-complement/plan.json'
PROTOCOL = 'atlas-native-lift-lockstep-v1'


def design():
    prior = read(PROFILES)
    need(digest(prior) == 'ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821', 'policy identity')
    profiles = prior['profiles']
    cat = host.catalog()
    need(digest(cat) == '4c78b0f40f86b0ff0436a80a83759da3abd32d043fd734164ea6e989a4db95c6' and
         [s['index'] for s in cat['starts']] == list(range(16)), 'qualification drift')
    jobs = {model:[] for model in MODELS}
    for model, h in zip(MODELS,(10,12),strict=True):
        profile = profiles[model]
        need(profile['horizon'] == h and profile['identity']['reset_seed'] == 60500, 'horizon or reset')
        for s in cat['starts']:
            for role, request in enumerate(s['requests']):
                # No route, runtime, split, H, shard or worker path can mint another physical attempt.
                key = digest([task.VERSION, profile['identity'], request])
                jobs[model].append(dict(key=key, request=request, quartet=s['id'], index=s['index'], role=role,
                                        seed=s['seed'], screen=digest(s['screen']), bddl=s['bddl'][role]))
    need(len({r['key'] for batch in jobs.values() for r in batch}) == 128, 'duplicate request')
    files = [Path(__file__), Path(run.__file__), HERE/'execute446.py', ROOT/'scripts/vla_diag.py',
             ROOT/'scripts/vla_diag_worker.py', ROOT/'scripts/vla_diag_pair_runtime.py']
    plan = dict(protocol=PROTOCOL, host=host.host_pin(), catalog=digest(cat), profiles=profiles, phases=PHASES,
                jobs=jobs, ticks=task.TICKS, hz=20, wall_ns=task.WALL_NS, stride=run.STRIDE,
                sources={p.relative_to(ROOT).as_posix():source(p) for p in files})
    return cat, plan


def rows(plan, model, phase):
    return [j for j in plan['jobs'][model] if j['index'] in PHASES[phase]]


def clocks(stats, h):
    ticks, reset = stats['ticks'], stats['reset']
    need(len(ticks) == task.TICKS and len(reset) == 2 and all(type(t) is int for t in [*reset,*ticks]) and
         0 < reset[0] < reset[1] < ticks[0] and all(x < y for x,y in zip(ticks,ticks[1:])) and
         ticks[-1] == stats['wall_ns'] < task.WALL_NS and valid(stats['proposed']) and valid(stats['commands']) and
         stats['discarded'] == (-task.TICKS)%h and (stats['discarded'] or stats['proposed'] == stats['commands']),
         'budget or proposal accounting')
    wait = reset[1]-reset[0]
    model = 0
    for q, (i, used) in zip(stats['queries'],run.schedule(h),strict=True):
        need(set(q) == {'t','used','begin','sent','received','model_ns','packet','native'} and
             all(type(q[k]) is int for k in ('t','used','begin','sent','received','model_ns')) and
             (q['t'],q['used']) == (i,used) and valid(q['packet']) and valid(q['native']) and
             (ticks[i-1] if i else reset[1]) <= q['begin'] < q['sent'] < q['received'] < ticks[i] and
             0 < q['model_ns'] <= q['received']-q['sent'], 'unbound query or timing')
        wait += q['received']-q['sent']
        model += q['model_ns']
    need(wait == stats['wait_ns'] < ticks[-1], 'wait drift')
    return dict(wall_ns=ticks[-1], wait_ns=wait, worker_ns=model, sim_ns=14_000_000_000,
                reset_ns=reset[1]-reset[0], calls=len(stats['queries']), unused=stats['discarded'])


def grade(s, job, h, u):
    m, replay, first = u['motion'], u['replay'], u['first']
    need(view.verify(first,job['key'],job['screen'],digest(first))['admitted'] and
         first['reference'] == first['observed'] == view.project(s['screen']), 'different start')
    need(set(m) == {'key','start','commands','raw','states','sim_us','delivered','signals'} and
         m['key'] == job['key'] and m['start'] == digest(s['screen']['start']) and m['sim_us'] == 14_000_000 and
         replay['replayed'] == digest(m) and 0 < replay['replay_ns'] < task.WALL_NS and
         valid(u['blocks']) and replay['attested'] == digest([digest(m),u['blocks']]) and
         len(m['delivered']) == task.TICKS//run.STRIDE and all(map(valid,[m['commands'],m['raw'],m['states'],*m['delivered']]))
         and m['commands'] == u['stats']['commands'], 'unbound physics or replay')
    role = job['role']
    g = host.judge(m['signals'],role)
    other = task.score(m['signals'],role^2)
    target = role//2
    firsts = [x['grips'][0]['start'] if x['grips'] else task.TICKS+1 for x in (g,other)]
    which = ('neither' if min(firsts) > task.TICKS else 'both' if firsts[0] == firsts[1] else
             'target' if firsts[0] < firsts[1] else 'alternative')
    return dict(quartet=s['id'], role=role, grade=g, handbacks=[], first_grasp=which,
                touched=any(x[12] & (1 << target) for x in m['signals']),
                loaded=any(host.load(x,target) for x in m['signals']),
                opposite_grasp=bool(other['grips']), clock=clocks(u['stats'],h))


def summary(items):
    c = host.summarize(items)
    clock = Counter()
    counts = Counter()
    for row in items:
        clock.update(row['clock'])
        counts.update({k:int(row[k]) for k in ('touched','loaded','opposite_grasp')})
    clock['wall_minus_sim_ns'] = clock['wall_ns']-clock['sim_ns']
    clock['wait_minus_worker_ns'] = clock['wait_ns']-clock['worker_ns']
    return {**{k:c[k] for k in ('requests','quartets','all_four','any_in_group','matrix','wrong_instruction','episodes')},
            'clock':dict(clock), 'stages':dict(counts), 'first_grasp':dict(Counter(r['first_grasp'] for r in items))}


def assess(data, model, phase, ev):
    cat, plan = data
    need(ev['plan'] == digest(plan) and (model,phase) == (ev['model'],ev['phase']) and
         set(ev) == {'plan','model','phase','units'}, 'wrong release')
    out = []
    for j, u in zip(rows(plan,model,phase),ev['units'],strict=True):
        out.append(grade(cat['starts'][j['index']],j,plan['profiles'][model]['horizon'],u))
    return out


def compare(data, phases, load):
    results, initial = {}, {}
    for model in MODELS:
        items = []
        for phase in phases:
            doc = load(model,phase)
            items.extend(assess(data,model,phase,doc))
            for j, u in zip(rows(data[1],model,phase),doc['units'],strict=True):
                packet = u['stats']['queries'][0]['packet']
                need(initial.setdefault(j['request'],packet) == packet, 'unequal first policy inputs')
        results[model] = summary(items)
    return dict(plan=digest(data[1]), paired=len(initial), initial=digest(initial), models=results)


def file(model, phase, ext):
    return HERE/f'{model}-{phase}.{ext}'


def opened(model, phase):
    raw = gzip.decompress(file(model,phase,'json.gz').read_bytes())
    doc = json.loads(raw)
    need(raw == (canonical(doc)+'\n').encode('ascii') and digest(doc) == read(file(model,phase,'seal.json'))['evidence'],
         'evidence drift')
    return doc


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--verify', choices=['pilot','rest','both'])
    group.add_argument('--plan',action='store_true')
    cli.add_argument('--expect')
    args = cli.parse_args()
    data = design()
    if args.plan:
        print(digest(data[1]))
    else:
        phases = list(PHASES) if args.verify == 'both' else [args.verify]
        card = compare(data,phases,opened)
        need(not args.expect or digest(card) == args.expect, 'changed card')
        print(canonical(card))
        print(digest(card))
