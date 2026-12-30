"""Same picture, opposite instructions; same request, a different partner. No policy calls."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_atlas_components as core
from vla_diag_atlas_components import bank, digest, need, valid_hash

VERSION = 'atlas-partner-triangle-v1'
ATOMS = ('ap', 'ar', 'bp', 'br')
METRICS = ('grasp', 'ever_strict', 'strict', 'tolerant', 'first_pass')


def parse(path):
    def pairs(items):
        out = dict(items)
        need(len(out) == len(items), 'duplicate JSON key')
        return out
    return json.loads(Path(path).read_bytes(), object_pairs_hook=pairs)


def graph(sites):
    """An edge is one picture and one receiver; vertices are object categories, not slots."""
    groups = defaultdict(dict)
    for name, i in sites:
        scene = bank.SCENES[name]
        slots = scene.start(i)['slots_mm']
        # Layout 4 can be mirrored per scene. Identity of the template, not raw coordinates.
        template = digest([slots[o] for o in scene.objects])
        for symbol, dest in zip('pr', scene.objects[2:4], strict=True):
            part = groups[scene.arena, i, template, dest, symbol]
            pair = (scene.a, scene.b)
            need(pair not in part, 'duplicate partner edge')
            part[pair] = name
    levels = []
    for (room, i, template, dest, symbol), edges in sorted(groups.items()):
        triangles, wedges = [], {'fixed_slot': [], 'changed_slot': []}
        neighbors = defaultdict(list)
        for pair, name in sorted(edges.items()):
            for j, target in enumerate(pair):
                neighbors[target].append((name, 'ab'[j]+symbol))
        for target in sorted(neighbors):
            for first, second in combinations(neighbors[target], 2):
                need(bank.SCENES[first[0]].detail(first[1])['instruction'] ==
                     bank.SCENES[second[0]].detail(second[1])['instruction'], 'different instruction')
                kind = 'fixed_slot' if first[1] == second[1] else 'changed_slot'
                wedges[kind].append([list(first), list(second)])
        for trio in combinations(bank.TARGETS, 3):
            keys = list(combinations(trio, 2))
            if all(k in edges for k in keys):
                triangles.append([edges[k] for k in keys])
        levels.append(dict(room=room, layout=i, template=template, receiver=dest, symbol=symbol,
                           edges=sorted(edges.values()), triples=triangles, swaps=wedges))
    return levels


def inventory(levels):
    appearances = Counter((name, g['layout'], g['symbol']) for g in levels for t in g['triples'] for name in t)
    edges = [(n, g['layout'], g['symbol']) for g in levels for n in g['edges']]
    sides = {k: sum(len(g['swaps'][k]) for g in levels) for k in ('fixed_slot', 'changed_slot')}
    def units(rows):
        return dict(starts=len({(n, i) for n, i, _ in rows}), edges=len(rows), requests=2*len(rows),
                    meanings=len({bank.SCENES[n].detail(o+r)['semantic_id'] for n, _, r in rows for o in 'ab'}))
    return dict(all=units(edges), in_triples=units(appearances), triples=sum(len(g['triples']) for g in levels),
                edge_uses_in_triples=sum(appearances.values()), max_uses=max(appearances.values(), default=0),
                swaps=sides, groups=len(levels))


def freeze(registrations, profiles):
    """List of policies; each supplies one or more (plan, trusted pin) pairs. No outcomes."""
    need(len(registrations) == len(profiles) > 0 and all(valid_hash(p) for p in profiles), 'bad profiles')
    parents, sites, profiles_ok, seeds = [], None, [], set()
    for parts, wanted in zip(registrations, profiles, strict=True):
        need(parts, 'empty policy')
        identity, horizon = parts[0][0]['identity'], parts[0][0]['horizon']
        states, reasons = {}, {}
        for plan, pin in parts:
            core.index(plan, pin)
            need(plan['identity'] == identity and plan['horizon'] == horizon, 'policy or horizon changed')
            for start in plan['starts']:
                k = (start['scene'], start['init'])
                need(k not in states, 'duplicated start')
                states[k] = digest({f: start[f] for f in ('trace', 'handover', 'rgb')})
                p = [start['profiles'][a] for a in ATOMS]
                reasons[k] = 'missing' if None in p else ('changed' if set(p) != {wanted} else 'ok')
        need(sites is None or states == sites, 'different starts, reset or images')
        sites = states
        seeds.add(identity['reset_seed'])
        profiles_ok.append(reasons)
        parents.append(dict(identity=digest(identity), horizon=horizon, profile=wanted, pins=[p for _,p in parts]))
    need(len(seeds) == 1 and len({p['identity'] for p in parents}) == len(parents), 'unpaired seed or repeated policy')
    kept, excluded = [], []
    for k in sorted(sites):
        why = [r[k] for r in profiles_ok]
        if set(why) != {'ok'}:
            excluded.append(dict(scene=k[0], layout=k[1], reasons=why))
        else:
            kept.append(k)
    need(kept, 'no matched quartet')
    levels = graph(kept)
    return dict(schema=VERSION, parents=parents, candidates=len(sites), inputs=digest(sorted(sites.items())),
                excluded=excluded, levels=levels, count=inventory(levels))
