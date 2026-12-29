"""Recover the registration from the four verified 182 bundles. No policy calls or training."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
import vla_diag_rua_transfer as task
from vla_diag_rua_transfer import digest, encode, need, read
import vla_diag_atlas_workspace_overlap as overlap
from vla_diag_atlas_workspace_overlap import core, workspace

PINS = (('e201eda6ade8187a27f990dac1b5e65c1db16438be81b0c9623e4032cac7b5b2',
         '42a70880de2d8f2ca6151210b198103131e6fe85ffbab28290deb836e329ce60'),
        ('92dcf29312d6d6828a0e11a48ba97259ef35c170efdc1fbb639ed8beaf9a989e',
         'cbe7da25591bdacbe277cc078f6f452434f0b0f82f1445c82da52c9afba5539c'))
PROFILES = ('3eaf19a0626654b8828d4c24053db78e64c9e639edb8b5259f2c5afe10c0d181',
            '3ce297e5fccde82b14ff6a3d508766228cca0900c890ac7a31d50c1cfdc79667')
GOALS = ('ap', 'ar', 'bp', 'br')


def bundles(folder, pins=PINS):
    return [[(read(folder/f'{name}{i}-plan.json'), pin, read(folder/f'{name}{i}-results.json'))
             for i, pin in enumerate(pair)] for name, pair in zip(('left','right'), pins, strict=True)]


def paired_start(left, right, profiles):
    a, b = left, right
    need(a['scene'] == b['scene'] and a['init'] == b['init'], 'different policy starts')
    shared = [{k: s[k] for k in ('trace', 'handover', 'rgb')} for s in (a, b)]
    need(shared[0] == shared[1], 'camera or state mismatch')
    agreed = [all(s['profiles'][goal] == profile for s, profile in zip((a,b), profiles, strict=True))
              for goal in GOALS]
    return a['init'], digest(shared[0]), agreed


def prepare(panels, profiles):
    """Only original plan metadata determines inclusion. Validate all 6 outcomes at every start first."""
    check = overlap.compare(*panels, profiles)
    need(check['complete'], 'partial parent submission')
    positions, commits = {}, []
    for x, y in zip(*panels, strict=True):
        indexes = []
        for plan, pin, results in (x, y):
            indexes.append({s['scene']: s for s in plan['starts']})
            commits.append([pin, digest(sorted(results['rows'], key=lambda r:r['result']['key']))])
        need(indexes[0].keys() == indexes[1].keys(), 'different scene inventory')
        for name, first in indexes[0].items():
            i, start, agreed = paired_start(first, indexes[1][name], profiles)
            scene = core.bank.SCENES[name]
            ref = positions.setdefault((scene.objects[3],scene.objects), {})
            need(scene.arena not in ref, 'duplicate room')
            keys, prompts = [], []
            for goal in GOALS:
                t = core.Trial(name, i, goal)
                prompts.append(t.prompt)
                keys.append([t.key(budget=280, **p['identity']) for p, _, _ in (x,y)])
            ref[scene.arena] = (i, prompts, dict(input=start, keys=keys), agreed)
    routes, exclusions = [], {}
    for kind, rooms in workspace.ROOMS.items():
        groups = []
        counts = dict(missing_room=0, changed_layout=0, unmatched_or_missing_response_profile=0)
        for (k, _), sides in sorted(positions.items()):
            if k != kind:
                continue
            if set(sides) != set(rooms):
                counts['missing_room'] += 4
                continue
            a, b = (sides[room] for room in rooms)
            need(a[1] == b[1], 'changed language')
            if a[0] != b[0]:
                counts['changed_layout'] += 4
            elif not all(a[3]+b[3]):
                # In this panel either all four singles were eligible, or none.
                need(not any(x and y for x, y in zip(a[3], b[3], strict=True)), 'partial quartet')
                counts['unmatched_or_missing_response_profile'] += 4
            else:
                groups.append(dict(layout=a[0], prompts=a[1], starts=[a[2], b[2]]))
        prev = check['scores'][kind]['single']
        need(len(groups)*4 == prev['request_pairs'] == 4*prev['complete_groups'] and
             {k:v for k,v in counts.items() if v} == prev['excluded'], 'independent admission disagrees')
        routes.append(dict(rooms=list(rooms), groups=groups))
        exclusions[kind] = counts
    skills = [digest(side[0][0]['identity']) for side in panels]
    return dict(schema=task.VERSION, skills=skills, routes=routes, parent=digest([profiles, commits])), exclusions


def verify(plan):
    keys = task.validate_plan(plan, digest(plan))
    need(len(keys) == 992 and [len(r['groups']) for r in plan['routes']] == [30,32], 'wrong common panel')
    folds = []
    for route in plan['routes']:
        sizes, assignments = [], []
        for i, g in enumerate(route['groups']):
            bg = task.background_indices(route, i)
            names = {task.parts(route['groups'][j]['prompts'][r])[0] for j,r in bg}
            need(len(names) == 8 and len(bg) % 2 == 0 and all(task.parts(q)[0] not in names for q in g['prompts']),
                 'name leak, incomplete vocabulary, or unbalanced examples')
            sizes.append(len(bg))
            assignments.append(bg)
        folds.append(dict(rooms=route['rooms'], groups=len(sizes), background=[min(sizes),max(sizes)],
                          schedule=digest(assignments)))
    return dict(plan=digest(plan), physical_keys=len(keys), directions=folds)


def save(path, payload):
    with path.open('xb') as f:
        f.write(encode(payload) + b'\n')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path)
    ap.add_argument('--freeze', action='store_true')
    args = ap.parse_args()
    plan, excluded = prepare(bundles(args.folder), PROFILES)
    print(excluded, verify(plan))
    if args.freeze:
        save(HERE/'plan.json', plan)
    need(encode(plan) == encode(read(HERE/'plan.json')), 'frozen roster changed')
