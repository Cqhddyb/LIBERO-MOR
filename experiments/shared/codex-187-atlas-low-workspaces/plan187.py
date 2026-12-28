"""Cross-check an opt-in bank against AT01 without importing any original task files."""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
from hashlib import sha256
from importlib import metadata, util
from itertools import combinations,product
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'codex-031-atlas'))
from bank_audit import OBJECTS, bank, encode, need, parse, sha
import vla_diag_atlas_low as low

ORIGINAL = 'e2c3d04e29535422dc631e8c48255d54ddda679d232d6393ccd81932dc4239b8'
ASSETS = '60b83722610bdb991f6a361db0b804611f617543ccea456c4dd3f9224a9baf85'
EXTRA = {
    'scenes/libero_coffee_table_base_style.xml':'7fe7417a4eb449670d0b7a2cf3f770435b0e476e1aaf0dd34c91d4845805ffd7',
    'scenes/libero_floor_base_style.xml':'df092a7d8ac7a5c4d1ce48e9a6dacf2f7ebaa362580e20de46d9644f3d5d1039',
    'scenes/coffee_table_seats/FabricLeatherBuffaloRustic001_COL_VAR1_4K.png':'6fabe46d134c4e0c7058795535df2e84a34bd5e2af83f881037a398f20629d57',
    'scenes/coffee_table_seats/visual/coffee_table_seats_vis.msh':'a206214be7f9ebb9d1a0358fffe07efbdae513e822371803480da67d4b7ae0fd',
    'scenes/short_coffee_table/Marble062_COL_4K.png':'6cc288b8006e1931f1904ae50741539e4c44c1ed67686822386c96aad013864c',
    'scenes/short_coffee_table/visual/short_coffee_table_vis.msh':'e7f47b07696dce2187e9517ee02d62e02095ac80b7dfdf232861e41c8e3d1d05'}
KEYS = ('scene_id','scene_task_id','start_id','physical_sha256','seed','request_id','bddl_sha256','semantic_id')
COUNTS = (180,1080,900,900,900,5400,5400,210)
TABLES = ('coffee_table','floor')
ALT = ('basket','wooden_tray')
GOALS = ('ap','ar','bp','br','ap-br','ar-bp')


def save(path,doc):
    with path.open('xb') as f:
        f.write(encode(doc)+b'\n')


def read(path):
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    doc = json.loads(raw)
    need(raw==encode(doc)+b'\n','noncanonical file')
    return doc


def assets():
    src = read(HERE.parent/'codex-110-atlas-four-workspaces'/'assets.json')
    need(sha(encode(src)+b'\n')==ASSETS and src.keys().isdisjoint(EXTRA),'reference asset set changed')
    return src|EXTRA


def verify_assets():
    root = (ROOT/'libero/libero/assets').resolve(strict=True)
    expected = assets()
    for name,digest in expected.items():
        f = root/name
        need(f.resolve(strict=True)==f and sha(f.read_bytes())==digest,'asset mismatch: '+name)
    return sha(encode(expected))


def check(row,text):
    table,r,a,b = row['scene_id'].split('--')
    i,g = row['init'],row['goal']
    need(row['schema']=='atlas-low-v1' and row['status']=='candidate' and row['arena']==table in TABLES
         and row['receiver']==r in ALT and OBJECTS.index(a)<OBJECTS.index(b) and g in GOALS,'unregistered task')
    key = 'atlas-low-v1--'+row['scene_id']+'--s'+str(i)
    need(type(i) is int and i in range(5) and row['start_id']==key and row['request_id']==key+'--'+g and
         row['scene_task_id']==row['scene_id']+'--'+g and row['seed']==300000000+int(sha(key.encode())[:7],16),
         'incorrect identity')
    targets = (a,b,'plate',r,'white_yellow_mug')
    d = parse(text)
    need(d['problem']==['libero_'+table+'_manipulation'] and d[':domain']==['robosuite'] and
         d[':fixtures']==[table,'-',table] and d[':objects']==[v for o in targets for v in (o+'_1','-',o)]
         and d[':init']==[['On',o+'_1',table+'_slot_'+o] for o in targets],'wrong physical graph')
    need(d[':regions'][-1]==['contain_region',[':target',r+'_1']] and
         set(row['slots_mm'])==set(targets),'missing receiver or placement')
    coords = bank.LAYOUTS[i]
    if i==4 and int(sha((a+'--'+b).encode())[0],16)%2:
        coords = tuple((x,-y) for x,y in coords)
    for o,(x,y),region in zip(targets,coords,d[':regions'][:-1],strict=True):
        label,owner,box = region
        need((label,owner)==('slot_'+o,[':target',table]) and box[0]==':ranges' and len(box[1])==1 and
             row['slots_mm'][o]==[x,y] and list(map(float,box[1][0]))==rect(x,y),'incorrect layout')
    need(min(math.dist(u,v) for u,v in combinations(coords,2))>162,'slot spacing')
    links = {'ap':[(a,'plate')],'ar':[(a,r)],'bp':[(b,'plate')],'br':[(b,r)],
             'ap-br':[(a,'plate'),(b,r)],'ar-bp':[(a,r),(b,'plate')]}[g]
    atoms = [['on',obj+'_1','plate_1'] if dest=='plate' else ['in',obj+'_1',r+'_1_contain_region']
             for obj,dest in links]
    expected = 'put '+' and '.join('the '+o.removeprefix('akita_').replace('_',' ')+
                 (' on the plate' if t=='plate' else ' in the '+t.replace('_',' ')) for o,t in links)
    need(d[':goal']==[['And',*atoms]] and row['predicates']==atoms and
         d[':obj_of_interest']==[x+'_1' for pair in links for x in pair] and
         ' '.join(d[':language'])==row['instruction']==expected,'wrong instruction or predicate')
    need(sha(encode(sorted(atoms)))==row['semantic_id'] and sha(text.encode())==row['bddl_sha256'] and
         sha(text.split('  (:language')[0].encode())==row['physical_sha256'],'content drift')


def rect(x,y):
    return [v/1000 for v in (x-31,y-31,x+31,y+31)]


def catalog(records,audit):
    cols = {k:set() for k in KEYS}
    starts = defaultdict(list)
    h = sha256()
    for m,text in records:
        if audit:
            check(m,text)
        h.update(encode(m)+b'\n')
        for k in KEYS:
            cols[k].add(m[k])
        starts[m['start_id']].append(m)
    for rows in starts.values():
        need(tuple(r['goal'] for r in rows)==GOALS and len({r['instruction'] for r in rows})==6 and
             len({(r['physical_sha256'],r['seed']) for r in rows})==1,'unmatched goals')
        counts = Counter(tuple(atom) for r in rows for atom in r['predicates'])
        need(len(counts)==4 and set(counts.values())=={2},'goal imbalance')
    need(tuple(map(len,cols.values()))==COUNTS,'missing or repeated keys')
    return cols,h.hexdigest()


def schedule():
    old,pin = catalog(bank.rows(),False)
    need(pin==ORIGINAL,'AT01 not frozen')
    new,pin = catalog(low.rows(),True)
    need(all(not new[k]&old[k] for k in KEYS[:-1]) and old['semantic_id']==new['semantic_id'],
         'duplicate identity or novel goal')
    dev = ['--'.join((table,r,'chocolate_pudding','cream_cheese')) for table,r in product(TABLES,ALT)]
    ids = dev+sorted(new['scene_id']-set(dev))
    jobs = [dict(scene=k,**low.SCENES[k].start(0)) for k in ids]
    return dict(schema='low-admission-187-v1',manifest=pin,reference=ORIGINAL,assets=sha(encode(assets())),
                candidate_counts=dict(zip(KEYS,COUNTS,strict=True)),new_semantics=0,
                pilot=len(dev),goals=GOALS[-2:],jobs=jobs)


def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'different bank')
    return plan,sha(encode(plan))


def native():
    # Use the repository parser directly. No simulator, task database, or persisted input directory.
    path = ROOT/'libero/libero/envs/bddl_utils.py'
    spec = util.spec_from_file_location('parser187',path)
    parser = util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    h = sha256()
    parsed = 0
    with TemporaryDirectory() as tmp:
        path_bddl = Path(tmp)/'candidate.bddl'
        for row,text in low.rows():
            check(row,text)
            path_bddl.write_bytes(text.encode())
            d = parser.robosuite_parse_problem(str(path_bddl))
            table,r,a,b = row['scene_id'].split('--')
            objects = [a,b,'plate',r,'white_yellow_mug']
            need(d['problem_name']=='libero_'+table+'_manipulation' and d['fixtures']=={table:[table]} and
                 d['objects']=={k:[k+'_1'] for k in objects} and len(d['regions'])==6 and
                 d['regions'][r+'_1_contain_region']['target']==r+'_1','parser graph')
            need(d['initial_state']==[['on',k+'_1',table+'_slot_'+k] for k in objects] and
                 d['goal_state']==row['predicates'] and ' '.join(d['language_instruction'])==row['instruction']
                 and d['obj_of_interest']==[v for _,x,y in row['predicates'] for v in (x,y.removesuffix('_contain_region'))],
                 'parser request')
            for obj,xy in row['slots_mm'].items():
                slot = d['regions'][table+'_slot_'+obj]
                need(slot['target']==table and slot['ranges']==[rect(*xy)],'parser placement')
            h.update(encode(row)+b'\n')
            parsed += 1
    plan,pin = locked()
    need(parsed==5400 and plan['manifest']==h.hexdigest(),'incomplete parse')
    return dict(plan=pin,parser=sha(path.read_bytes().replace(b'\r\n',b'\n')),bddl=metadata.version('bddl'),
                manifest=plan['manifest'],parsed=parsed,physical_trials=0)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group()
    group.add_argument('--freeze',action='store_true')
    group.add_argument('--native',action='store_true')
    group.add_argument('--verify-assets',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',schedule())
    plan,pin = locked()
    print('candidate manifest',plan['manifest'],'| plan',pin,'| init-0 graphs',len(plan['jobs']))
    if args.native:
        doc = native()
        f = HERE/'native.json'
        if not f.exists():
            save(f,doc)
        need(read(f)==doc,'native parser or version drift')
        print(doc)
    if args.verify_assets:
        print('assets',verify_assets())
