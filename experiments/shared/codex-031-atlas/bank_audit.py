"""Independent syntax, assignment and matched-start audit of AT01; never loads assets."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import sys
from collections import Counter, defaultdict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_atlas as bank

OBJECTS = ('alphabet_soup butter chocolate_pudding cream_cheese macaroni_and_cheese milk '
           'popcorn akita_black_bowl red_coffee_mug porcelain_mug').split()
ROOMS = {
    'main': ('libero_tabletop_manipulation', 'main_table', 'table', 'basket'),
    'kitchen': ('libero_kitchen_tabletop_manipulation', 'kitchen_table', 'kitchen_table', 'wooden_tray'),
    'living': ('libero_living_room_tabletop_manipulation', 'living_room_table', 'living_room_table', 'basket'),
    'study': ('libero_study_tabletop_manipulation', 'study_table', 'study_table', 'wooden_tray'),
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def encode(x):
    return json.dumps(x, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()


def receipt_sum(values):
    """Reproduce original ordered addition even on Python 3.12+ (compensated sum)."""
    total = 0
    for item in values:
        total += item
    return total


def sha(s):
    return hashlib.sha256(s).hexdigest()


def parse(text):
    stack = [[]]
    for item in re.findall(r'\(|\)|[^\s()]+', text):
        if item == '(':
            stack.append([])
        elif item == ')':
            need(len(stack) > 1, 'unbalanced BDDL')
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(item)
    need(len(stack) == 1 and len(stack[0]) == 1 and stack[0][0][0] == 'define', 'BDDL root')
    nodes = stack[0][0][1:]
    expected = 'problem :domain :regions :fixtures :objects :init :language :obj_of_interest :goal'.split()
    need([node[0] for node in nodes] == expected, 'BDDL fields')
    return {n[0]: n[1:] for n in nodes}


def check(m, text):
    need(m['schema'] == 'atlas-transfer-v1' and m['status'] == 'candidate', 'release status')
    need(not re.search('orange[ _]juice|salad[ _]dressing|tomato[ _]sauce', text+' '+str(m), re.I), 'sealed')
    room, a, b = m['scene_id'].split('--')
    problem, surface, fixture, alt = ROOMS[room]
    need(m['arena'] == room and OBJECTS.index(a) < OBJECTS.index(b), 'arena/pair')
    start = f"atlas-transfer-v1--{m['scene_id']}--s{m['init']}"
    need(type(m['init']) is int and 0 <= m['init'] < 5 and m['start_id'] == start, 'init')
    need(m['seed'] == 63100 + int(sha(start.encode())[:7], 16), 'seed')
    need(m['request_id'] == start+'--'+m['goal'] and
         m['scene_task_id'] == m['scene_id']+'--'+m['goal'], 'request key')
    need(sha(text.encode()) == m['bddl_sha256'] and
         sha(text.partition('  (:language')[0].encode()) == m['physical_sha256'], 'hash')
    d = parse(text)
    need(d['problem'] == [problem] and d[':domain'] == ['robosuite'] and
         d[':fixtures'] == [surface, '-', fixture], 'fixture')
    members = (a, b, 'plate', alt, 'white_yellow_mug')
    need(d[':objects'] == [v for o in members for v in (o+'_1','-',o)], 'object set')
    need(d[':init'] == [['On', o+'_1', surface+'_slot_'+o] for o in members], 'init order')
    need(len(d[':regions']) == 6 and d[':regions'][-1] == ['contain_region',[':target',alt+'_1']], 'receiver site')
    need(set(m['slots_mm']) == set(members), 'slot metadata')
    for obj, (name, target, rect) in zip(members, d[':regions'][:5], strict=True):
        need(name == 'slot_'+obj and target == [':target', surface] and rect[0] == ':ranges' and
             len(rect[1]) == 1, 'region ref')
        x, y = m['slots_mm'][obj]
        h = 31 if room == 'main' else 2
        need([float(t) for t in rect[1][0]] == [(x-h)/1000,(y-h)/1000,(x+h)/1000,(y+h)/1000], 'region bounds')
    need(min(math.dist(x,y) for x,y in itertools.combinations(m['slots_mm'].values(),2)) > 162, 'slot spacing')
    links = {'ap': [(a,'plate')], 'ar': [(a,alt)], 'bp': [(b,'plate')], 'br': [(b,alt)],
             'ap-br': [(a,'plate'),(b,alt)], 'ar-bp': [(a,alt),(b,'plate')]}[m['goal']]
    atoms = [['on', o+'_1', 'plate_1'] if r == 'plate' else ['in',o+'_1', r+'_1_contain_region'] for o,r in links]
    need(d[':goal'] == [['And', *atoms]] and atoms == m['predicates'] and
         sha(encode(sorted(atoms))) == m['semantic_id'], 'semantics')
    need(d[':obj_of_interest'] == [o+'_1' for pair in links for o in pair], 'objects of interest')
    language = 'put '+' and '.join('the '+o.replace('akita_', '').replace('_',' ')+
               (' on the plate' if r == 'plate' else ' in the '+r.replace('_',' ')) for o,r in links)
    need(language == m['instruction'] == ' '.join(d[':language']), 'instruction')


def audit(records):
    ids, tasks, semantic, seeds = set(), set(), set(), set()
    starts, scenes = defaultdict(list), defaultdict(set)
    digest = hashlib.sha256()
    for m, text in records:
        check(m, text)
        need(m['request_id'] not in ids, 'duplicate request')
        ids.add(m['request_id'])
        starts[m['start_id']].append(m)
        tasks.add(m['scene_task_id'])
        semantic.add(m['semantic_id'])
        scenes[m['scene_id']].add(m['physical_sha256'])
        seeds.add(m['seed'])
        digest.update(encode(m)+b'\n')
    expected = {f'{room}--{a}--{b}' for room in ROOMS for a,b in itertools.combinations(OBJECTS,2)}
    need(set(scenes) == expected and all(len(x) == 5 for x in scenes.values()), 'scene bank or layouts')
    for group in starts.values():
        need(len({r['physical_sha256'] for r in group}) == 1 and len({r['seed'] for r in group}) == 1,
             'not matched')
        need(len(group) == len({r['instruction'] for r in group}) == len({r['semantic_id'] for r in group}) == 6,
             'missing or indistinguishable requests')
        counts = Counter(tuple(atom) for r in group for atom in r['predicates'])
        need(len(counts) == 4 and set(counts.values()) == {2}, 'assignment balance')
    need((len(seeds),len(starts),len(tasks),len(semantic),len(ids)) == (900,900,1080,210,5400), 'coverage')
    return dict(protocol='AT01-scene-bank-v1', manifest_sha256=digest.hexdigest(),
                arenas=len(ROOMS), scene_graphs=len(scenes), semantic_goals=len(semantic),
                scene_tasks=len(tasks), matched_starts=len(starts), requests=len(ids),
                verified_physical_starts=0, policy_runs=0, status='candidate',
                scope='Syntax, uniqueness and balance only. Not proof of physical feasibility or model performance.')


if __name__ == '__main__':
    result = audit(bank.rows())
    pin = HERE/'candidate.json'
    if pin.is_file():
        need(result == json.loads(pin.read_bytes()), 'published bank drift')
    print(json.dumps(result, indent=2, sort_keys=True))
