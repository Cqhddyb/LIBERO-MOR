"""Count placement coverage, not success. Python 3.10+, standard library.

Input is evaluator-side task metadata plus externally verified request identities.
No policy calls, scheduling, scoring, or inference of training exposure.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def units(rows):
    """A goal is an unordered conjunction of grounded predicates, not a sentence."""
    goals = defaultdict(set)
    for row in rows:
        goals[row['semantic_id']].add(row['arena'])
    counts = Counter(len(rooms) for rooms in goals.values())
    def count(key):
        return len({r[key] for r in rows})
    require(count('request_id') == len(rows), 'expected distinct requests')
    return dict(workspaces=count('arena'), graphs=count('scene_id'), starts=count('start_id'),
                scene_tasks=count('scene_task_id'), semantics=len(goals), requests=len(rows),
                goals_by_number_of_workspaces={str(k): counts[k] for k in sorted(counts)})


def subset(rows, requests):
    """Count *verified* IDs supplied by another evaluator. Does not verify model evidence."""
    require(type(requests) is list and requests and all(type(k) is str for k in requests)
            and len(set(requests)) == len(requests), 'empty or duplicate request roster')
    index = {r['request_id']: r for r in rows}
    require(len(index) == len(rows) and set(requests) <= index.keys(), 'unrecognized request')
    selected = [index[k] for k in requests]
    require(not any(r['camera_excluded'] for r in selected), 'excluded request')
    return units(selected)


class Inventory:
    """Deduplicate overlaps across manifests; reject aliases and repeated model evidence."""
    def __init__(self):
        self.tasks = {}
        self.map = {}
        self.profiles = {}

    def bind(self, key, value):
        require(self.map.setdefault(key, value) == value, 'inconsistent ' + key[0])

    def add(self, task, objects, frame):
        t = task
        rid, start, scene = t['request_id'], t['start_id'], t['scene_id']
        goal, assignment = t['semantic_id'], t['scene_task_id']
        atoms = sorted(t['predicates'])
        require(type(t['seed']) is type(t['init']) is int and len(objects) == len(set(objects)) == 5
                and len(atoms) in (1, 2) and len(set(map(tuple, atoms))) == len(atoms)
                and goal == digest(atoms), 'invalid grounded task')
        graph = (t['arena'], tuple(objects))
        spec = (t['arena'], t['physical_sha256'], t['seed'])
        self.bind(('graph', scene), graph)
        self.bind(('graph alias', graph), scene)
        self.bind(('start', start), (scene, t['init'], spec))
        self.bind(('start alias', spec), start)
        self.bind(('assignment', assignment), (scene, goal))
        self.bind(('assignment alias', scene, goal), assignment)
        self.bind(('request alias', start, goal), rid)
        self.bind(('request', rid), digest(t))
        if rid not in self.tasks:
            row = {k:t[k] for k in ('arena','scene_id','scene_task_id','start_id','request_id','seed',
                                    'physical_sha256','bddl_sha256','semantic_id','goal')}
            self.tasks[rid] = dict(**row, objects=list(objects), predicates=atoms, frames=[],
                                   camera_excluded=False, complete={}, partial={})
        frames = self.tasks[rid]['frames']
        require(frame not in frames, 'duplicate in one frame')
        frames.append(frame)
        return rid

    def exclude(self, rid):
        row = self.tasks[rid]
        require(not row['complete'] and not row['partial'] and not row['camera_excluded'], 'exclusion conflict')
        row['camera_excluded'] = True

    def record(self, rid, model, identity, source, *, partial=False):
        row = self.tasks[rid]
        require(not row['camera_excluded'] and model not in row['complete'] and model not in row['partial'],
                'excluded request or duplicate model evidence')
        require(type(partial) is bool and type(model) is str and model and type(source) is str and source
                and set(identity) == {'policy','adapter','reset_seed'} and type(identity['reset_seed']) is int,
                'invalid evidence identity')
        key = digest(identity)
        self.bind(('policy alias', key), model)
        require(self.profiles.setdefault(model, key) == key, 'changed model identity')
        row['partial' if partial else 'complete'][model] = source

    def rows(self):
        return [self.tasks[k] for k in sorted(self.tasks)]


def coverage(rows, models, *, include_partial=False):
    """Intersection is taken on exact request IDs *before* collapsing meanings."""
    measured = {m:set() for m in sorted(models)}
    for r in rows:
        policies = r['complete'].keys()
        if include_partial:
            policies = policies | r['partial'].keys()
        for m in policies:
            measured[m].add(r['request_id'])
    union = set.union(*measured.values())
    def select(ids):
        return units([r for r in rows if r['request_id'] in ids])
    common = {'+'.join(group):select(set.intersection(*(measured[m] for m in group)))
              for n in range(2, len(measured)+1) for group in combinations(measured, n)}
    return dict(union=select(union), model_requests=sum(map(len, measured.values())),
                by_model={m:select(ids) for m,ids in measured.items()}, same_request=common)
