"""Strict, offline audit of the two-bin candidates and disjointness from Atlas and packing."""
from __future__ import annotations

import argparse
from functools import lru_cache
from importlib import metadata, util
from itertools import combinations
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-187-atlas-low-workspaces'))
import plan187 as old
from plan187 import bank, encode, low, need, parse, read, save, sha
import vla_diag_atlas_two_bins as bins

PARSER = old.ROOT/'libero/libero/envs/bddl_utils.py'
PREVIOUS = HERE.parent/'codex-221-atlas-shared-receiver'/'plan.json'
PILOT = (('akita_black_bowl', 'porcelain_mug'), ('chocolate_pudding', 'cream_cheese'))
SURFACES = ('coffee_table', 'floor')
DEST = ('wooden_tray', 'basket')
SLOTS = ((-191, -87), (-191, 87), (31, -205), (31, 205), (170, 0))
GOALS = ('ap-br', 'ar-bp')


def check(s, branch, row, text):
    """Reconstruct the state and request independently of the assignment compiler."""
    table, a, b = s.arena, s.a, s.b
    key = '--'.join(('two-bins', table, a, b))
    start = 'atlas-two-bins-v1--' + key + '--s0'
    need(table in SURFACES and old.OBJECTS.index(a) < old.OBJECTS.index(b) and branch in GOALS,
         'unregistered two-bin identity')
    objs = (a, b, *DEST, 'white_yellow_mug')
    dest = DEST if branch == 'ap-br' else DEST[::-1]
    links = list(zip((a, b), dest, strict=True))
    pred = [['in', x+'_1', y+'_1_contain_region'] for x, y in links]
    words = 'put '+' and '.join('the '+x.removeprefix('akita_').replace('_', ' ')+' in the '+y.replace('_', ' ')
                                for x, y in links)
    need(row['scene_id'] == s.id == key and row['schema'] == 'atlas-two-bins-v1' and row['arena'] == table and
         row['start_id'] == start and row['seed'] == 600000000+int(sha(start.encode())[:7], 16) and
         row['scene_task_id'] == key+'--'+branch and row['request_id'] == start+'--'+branch and
         row['status'] == 'candidate' and row['destinations'] == {'p':DEST[0], 'r':DEST[1]} and
         type(row['init']) is int and row['init'] == 0 and row['goal'] == branch, 'identity drift')
    d = parse(text)
    need(d['problem'] == ['libero_'+table+'_manipulation'] and d[':domain'] == ['robosuite'] and
         d[':fixtures'] == [table,'-',table] and d[':objects'] == [t for o in objs for t in (o+'_1','-',o)] and
         d[':init'] == [['On',o+'_1',table+'_slot_'+o] for o in objs] and
         d[':regions'][5:] == [['contain_region',[':target',y+'_1']] for y in DEST] and
         set(row['slots_mm']) == set(objs), 'physical graph')
    for obj, xy, region in zip(objs, SLOTS, d[':regions'][:5], strict=True):
        tag, owner, bounds = region
        need(tag == 'slot_'+obj and owner == [':target',table] and row['slots_mm'][obj] == list(xy) and
             bounds[0] == ':ranges' and len(bounds[1]) == 1 and list(map(float,bounds[1][0])) == old.rect(*xy),
             'changed placement')
    need(d[':goal'] == [['And',*pred]] and row['predicates'] == pred and
         d[':obj_of_interest'] == [obj+'_1' for pair in links for obj in pair] and
         ' '.join(d[':language']) == words == row['instruction'] and sha(encode(sorted(pred))) == row['semantic_id']
         and sha(text.encode()) == row['bddl_sha256'] and
         sha(text.split('  (:language')[0].encode()) == row['physical_sha256'], 'changed task')


def graph(scene):
    return sha(encode([scene.arena, sorted(scene.objects)]))


@lru_cache(None)
def inventory():
    baseline = read(PREVIOUS)
    need(sha(encode(baseline)) == 'be7d70795ee54a70ba1a93214689b523547ec27277f10389c6f080c3e8c2421d',
         'previous packing roster')
    keys = ('seed', 'start_id', 'physical_sha256', 'request_id', 'bddl_sha256', 'semantic_id')
    reference = {k:set() for k in keys}
    for compiler in (bank, low):
        for row, _ in compiler.rows():
            for k in keys:
                reference[k].add(row[k])
    for j in baseline['jobs']:
        need(j['start'] in reference['start_id'] and j['seed'] in reference['seed'], 'unbound earlier packing start')
        for k, name in (('request_id','request'), ('bddl_sha256','bddl'), ('semantic_id','semantic')):
            reference[k].add(j[name])
    reference['graph'] = {graph(s) for mod in (bank, low) for s in mod.SCENES.values()}
    need(len(reference['semantic_id']) == 271 and len(reference['graph']) == 360, 'earlier census')
    return reference


def schedule():
    first = ['--'.join(('two-bins', room, a, b)) for a, b in PILOT for room in SURFACES]
    expected = {'--'.join(('two-bins', room, a, b)) for room in SURFACES for a, b in combinations(old.OBJECTS,2)}
    need(set(bins.SCENES) == expected and bins.BRANCHES == GOALS, 'incomplete bank')
    refs = inventory()
    seen = {k:set() for k in refs}
    jobs = []
    for key in first + sorted(expected-set(first)):
        s = bins.SCENES[key]
        rows = []
        for branch in GOALS:
            m, text = s.compile(0,branch)
            check(s,branch,m,text)
            rows.append(m)
            for k in refs:
                seen[k].add(graph(s) if k == 'graph' else m[k])
        a, b = rows
        need(all(a[k] == b[k] for k in ('seed','start_id','physical_sha256')) and
             len({tuple(atom) for row in rows for atom in row['predicates']}) == 4, 'not a paired reversal')
        jobs.append(dict(scene=key, graph=graph(s), start_id=a['start_id'], physical_sha256=a['physical_sha256'],
                         seed=a['seed'], tasks=[{k:r[k] for k in ('request_id','bddl_sha256','semantic_id')}
                                              for r in rows]))
    counts = {k:len(values) for k,values in seen.items()}
    need(all(not seen[k] & refs[k] for k in refs), 'a prior start, graph or task was reused')
    need(counts == {k:(180 if k in ('request_id','bddl_sha256') else 90) for k in refs}, 'cardinality')
    return dict(schema='atlas-two-bins-admission-v1', assets=sha(encode(old.assets())),
                goals=list(GOALS), pilot=len(first), candidate_counts=counts, jobs=jobs)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(schedule()) == encode(plan), 'changed two-bin roster')
    return plan, sha(encode(plan))


def native():
    spec = util.spec_from_file_location('parser224', PARSER)
    parser = util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    plan, pin = locked()
    total = 0
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'two_bins.bddl'
        for j in plan['jobs']:
            s = bins.SCENES[j['scene']]
            t = s.arena
            for g in GOALS:
                row, text = s.compile(0, g)
                path.write_bytes(text.encode())
                d = parser.robosuite_parse_problem(str(path))
                need(d['problem_name'] == 'libero_'+t+'_manipulation' and d['fixtures'] == {t:[t]} and
                     d['objects'] == {obj:[obj+'_1'] for obj in s.objects} and
                     d['initial_state'] == [['on', x+'_1', t+'_slot_'+x] for x in s.objects] and
                     d['goal_state'] == row['predicates'] and ' '.join(d['language_instruction']) == row['instruction']
                     and d['obj_of_interest'] == [z for _,x,y in row['predicates'] for z in (x,y.removesuffix('_contain_region'))],
                     'native task drift')
                reg = d['regions']
                need(len(reg) == 7 and all(reg[v+'_1_contain_region']['target'] == v+'_1' for v in DEST),
                     'missing bin region')
                for obj, xy in row['slots_mm'].items():
                    slot = reg[t+'_slot_'+obj]
                    need(slot['ranges'] == [old.rect(*xy)] and slot['target'] == t, 'native placement drift')
                total += 1
    return dict(plan=pin, parser=sha(PARSER.read_bytes().replace(b'\r\n',b'\n')), bddl=metadata.version('bddl'),
                parsed=total, physical_trials=0, policy_calls=0)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze', action='store_true')
    ap.add_argument('--native', action='store_true')
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',schedule())
    plan, pin = locked()
    print(pin, plan['candidate_counts'])
    if args.native:
        proof = native()
        f = HERE/'native.json'
        if not f.exists():
            save(f,proof)
        need(read(f) == proof,'different native parser or results')
        print(proof)
