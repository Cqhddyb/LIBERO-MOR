"""Second path: read the endpoint columns, build adjacency by object name, not registered triangles."""
from collections import Counter, defaultdict
from itertools import combinations
from plan298 import bank, PROFILES, digest, need, task

PARENT = '56df13d00d772605308cba856ad0b857b67bc838ca346948ad6b0d85f84c547f'


def decode(row):
    p, a = row['physical'], row['goal']
    proc = p['process']
    t, c = proc['terminal'], proc['collateral']
    final = p['endpoint']['window'][('ap','ar','bp','br').index(a)]
    goal = all(x in '13' for x in final)
    strict = goal and not t['terminal_contact_steps']
    target, = proc['stable_grips']
    grasps = proc['stable_grips'][target]
    low = (goal and target not in t['terminal_contact_steps'] and c['contact_ticks'] <= 2 and
           all(max(v['max_mm'], v['max_deg']) <= 10+1e-9 for v in c['by_body'].values()))
    first = low and strict and c['contact_ticks'] == 0 and len(grasps) == len(proc['close_segments']) == 1
    return dict(strict=strict, ever_strict=t['strict_first'] is not None, tolerant=low,
                first_pass=first, grasp=bool(grasps))


def graph_rows(regs, results):
    # Reconstruct the old source seal in panel-major order, regardless of receipt row order.
    commits, panels = [], []
    for parts, docs, profile in zip(regs, results, PROFILES, strict=True):
        rows = {}
        for (plan, pin), doc in zip(parts, docs, strict=True):
            commits.append([pin, digest(sorted(doc['rows'], key=lambda v: v['result']['key']))])
            by_key = {r['result']['key']: r['result'] for r in doc['rows']}
            for s in plan['starts']:
                if not all(s['profiles'][k] == profile for k in ('ap','ar','bp','br')):
                    continue
                n, i = s['scene'], s['init']
                scene = bank.SCENES[n]
                template = tuple(map(tuple, scene.start(i)['slots_mm'].values()))
                for g in ('ap','ar','bp','br'):
                    key = task.core.Trial(n, i, g).key(budget=280, **plan['identity'])
                    target, receiver = scene.assignments(g)[0]
                    other = scene.a if target == scene.b else scene.b
                    group = scene.arena, i, template, receiver
                    rows[group, target, other] = (decode(by_key[key]), g[0])
        panels.append(rows)
    commits = [commits[i] for i in (0, 2, 1, 3)]  # same panel on both policies before the next panel
    need(digest([PROFILES, commits]) == PARENT, 'not the archived outcome sources')
    common = panels[0].keys() & panels[1].keys()
    need(len(common) == 612, 'different common requests')
    return {k: (panels[0][k][0], panels[1][k][0], panels[0][k][1]) for k in common}


def cover(pairs):
    # Complement of a largest independent set. All ten categories include isolated vertices.
    vocab = bank.TARGETS
    for keep in range(len(vocab), -1, -1):
        count = sum(all(not p <= set(s) for p in pairs) for s in combinations(vocab, keep))
        if count:
            return dict(edges=len(pairs), minimum=len(vocab)-keep, optima=count)


def independent(regs, results, out):
    rows = graph_rows(regs, results)
    adjacent = defaultdict(set)
    for g, a, b in rows:
        adjacent[g, a].add(b)
    for j, report in enumerate([*out['policies'], out['common']]):
        for metric, expected in report['metrics'].items():
            hits = {k for k, v in rows.items() if (v[j][metric] if j != 2 else v[0][metric] and v[1][metric])}
            e, triples, changes, successes = Counter(), Counter(), [Counter(),Counter()], set()
            all_four = Counter()
            for g, a, b in hits:
                all_four[g[:3], frozenset((a,b))] += 1
            for (g, a), neighbors in adjacent.items():
                for b in neighbors:
                    if a < b:
                        v = int((g,a,b) in hits)+int((g,b,a) in hits)
                        e[v] += 1
                        if v == 2:
                            successes.add(frozenset((a,b)))
                for b, c in combinations(sorted(neighbors), 2):
                    left, right = (g,a,b), (g,a,c)
                    changes[int(rows[left][2] != rows[right][2])][int(left in hits)+int(right in hits)] += 1
                    if a < b and (g,b,c) in rows:
                        triples[sum((g,u,v) in hits and (g,v,u) in hits for u,v in combinations([a,b,c],2))] += 1
            result = dict(passed=len(hits), directions_per_edge=[e[k] for k in range(3)],
                          bidirectional_edges_per_triple=[triples[k] for k in range(4)],
                          fixed_slot=[changes[0][k] for k in range(3)], changed_slot=[changes[1][k] for k in range(3)],
                          complete_quartets=sum(n == 4 for n in all_four.values()), anchor_cover=cover(successes))
            need(result == expected, 'independent disagreement: '+metric)
        need(report['lost_by_end'] == report['metrics']['ever_strict']['passed']-report['metrics']['strict']['passed'],
             'lost completion count')
