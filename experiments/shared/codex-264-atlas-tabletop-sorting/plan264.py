"""Freeze and independently parse candidate sorting pairs. No simulation or policy."""
import argparse
from collections import Counter,defaultdict
from functools import lru_cache
from importlib import metadata,util
from itertools import combinations
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-224-atlas-two-bins'))
import plan224 as previous
from plan224 import need,encode,read,save,sha,old,GOALS,DEST,SLOTS,PARSER,parse
from bank_audit import ROOMS
import vla_diag_atlas_table_sorting as tables

SURFACES = ('main','kitchen','living','study')
PRIOR = '498672c26d23ebc571c1602cd2596af4226e84dc3bb763ee6a0567180833db82'
MEASURED = 'ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821'


def rectangle(table,x,y):
    half = 31 if table=='main_table' else 2
    return [v/1000 for v in (x-half,y-half,x+half,y+half)]


def check(scene,branch,m,text):
    room,a,b = scene.arena,scene.a,scene.b
    stem,table,fixture,_ = ROOMS[room]
    name = '--'.join(('two-bins',room,a,b))
    start = 'atlas-table-sorting-v1--'+name+'--s0'
    need(branch in GOALS and room in SURFACES and old.OBJECTS.index(a)<old.OBJECTS.index(b), 'unknown assignment')
    objs = (a,b,'wooden_tray','basket','white_yellow_mug')
    need(m['schema']=='atlas-table-sorting-v1' and m['scene_id']==name==scene.id and m['arena']==room and
         m['start_id']==start and m['seed']==900000000+int(sha(start.encode())[:7],16) and
         m['request_id']==start+'--'+branch and m['scene_task_id']==name+'--'+branch and
         type(m['init']) is int and m['init']==0 and m['status']=='candidate' and m['goal']==branch and
         m['destinations']=={'p':'wooden_tray','r':'basket'} and scene.objects==objs,'task identity')
    d = parse(text)
    need(d['problem']==[stem] and d[':domain']==['robosuite'] and d[':fixtures']==[table,'-',fixture]
         and d[':objects']==[k for v in objs for k in (v+'_1','-',v)]
         and d[':init']==[['On',v+'_1',table+'_slot_'+v] for v in objs]
         and d[':regions'][5:]==[['contain_region',[':target',v+'_1']] for v in DEST]
         and set(m['slots_mm'])==set(objs),'wrong scene or setup')
    for v,xy,region in zip(objs,SLOTS,d[':regions'][:5],strict=True):
        tag,owner,bounds = region
        need(m['slots_mm'][v]==list(xy) and owner==[':target',table] and tag=='slot_'+v and
             bounds[0]==':ranges' and len(bounds[1])==1 and
             list(map(float,bounds[1][0]))==rectangle(table,*xy),'slot geometry changed')
    links = list(zip((a,b),DEST if branch=='ap-br' else DEST[::-1],strict=True))
    preds = [['in',u+'_1',v+'_1_contain_region'] for u,v in links]
    words = 'put '+' and '.join('the '+u.removeprefix('akita_').replace('_',' ')+' in the '+v.replace('_',' ')
                               for u,v in links)
    need(d[':goal']==[['And',*preds]] and m['predicates']==preds and m['semantic_id']==sha(encode(sorted(preds)))
         and d[':obj_of_interest']==[v+'_1' for link in links for v in link]
         and m['instruction']==' '.join(d[':language'])==words and sha(text.encode())==m['bddl_sha256']
         and m['physical_sha256']==sha(text.split('  (:language')[0].encode()),'changed request')


def reference():
    # Never mutate the cached sets owned by the earlier checker.
    earlier = {k:set(v) for k,v in previous.inventory().items()}
    plan,pin = previous.locked()
    need(pin==PRIOR,'different low sorting roster')
    prior = read(HERE.parent/'codex-245-atlas-native-complement/plan.json')
    need(sha(encode(prior))==MEASURED,'different measured roster')
    index = {}
    for job in plan['jobs']:
        for k in ('start_id','physical_sha256','seed','graph'):
            earlier[k].add(job[k])
        for t in job['tasks']:
            for k in ('request_id','bddl_sha256'):
                earlier[k].add(t[k])
            index[t['request_id']] = t['semantic_id']
    covered = defaultdict(set)
    for r in prior['rows']:
        if r['layer']=='sorting':
            need(index[r['request']]==r['semantic'] and r['arena'] in previous.SURFACES,'unknown old meaning')
            covered[r['semantic']].add(r['arena'])
    meanings = set(index.values())
    counts = {k:len(covered[k]) for k in meanings}
    need(len(index)==180 and Counter(counts.values())=={0:8,1:58,2:24}, 'baseline drift')
    return earlier,counts


def schedule():
    references,counts = reference()
    names = {'--'.join(('two-bins',r,a,b)) for r in SURFACES for a,b in combinations(old.OBJECTS,2)}
    first = ['two-bins--'+r+'--akita_black_bowl--porcelain_mug' for r in SURFACES]
    need(set(tables.SCENES)==names and len(names)==180, 'incomplete table graphs')
    seen = defaultdict(set)
    jobs = []
    for name in first+sorted(names-set(first)):
        scene = tables.SCENES[name]
        tasks = []
        for branch in GOALS:
            m,text = scene.compile(0,branch)
            check(scene,branch,m,text)
            tasks.append(m)
            for k in references:
                seen[k].add(previous.graph(scene) if k=='graph' else m[k])
        a,b = tasks
        require_same = ('seed','start_id','physical_sha256','slots_mm')
        need(all(a[k]==b[k] for k in require_same) and len({tuple(p) for t in tasks for p in t['predicates']})==4,
             'not a reversal at a matched start')
        jobs.append(dict(scene=name,graph=previous.graph(scene),start_id=a['start_id'],seed=a['seed'],
                         physical_sha256=a['physical_sha256'],tasks=[{k:t[k] for k in
                             ('request_id','bddl_sha256','semantic_id')} for t in tasks]))
    need(seen['semantic_id']==set(counts) and not seen['semantic_id'] & references['semantic_id'], 'meaning drift')
    for k in seen.keys()-{'semantic_id'}:
        target = 360 if k in ('request_id','bddl_sha256') else 180
        need(len(seen[k])==target and not seen[k] & references[k], 'reused or missing '+k)
    return dict(schema='table-sorting-admission-v1',pilot=4,goals=list(GOALS),jobs=jobs,
                previous=PRIOR,measured=MEASURED,assets=sha(encode(old.assets())),prior_surfaces=counts)


@lru_cache(None)
def locked():
    roster = read(HERE/'plan.json')
    need(encode(roster)==encode(schedule()),'different plan')
    return roster,sha(encode(roster))


def native():
    spec = util.spec_from_file_location('parser264',PARSER)
    reader = util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    plan,pin = locked()
    n = 0
    with TemporaryDirectory() as folder:
        path = Path(folder)/'episode.bddl'
        for job in plan['jobs']:
            scene = tables.SCENES[job['scene']]
            stem,table,fixture,_ = ROOMS[scene.arena]
            for branch in GOALS:
                m,text = scene.compile(0,branch)
                path.write_bytes(text.encode())
                d = reader.robosuite_parse_problem(str(path))
                need(d['problem_name']==stem and d['fixtures']=={fixture:[table]}
                     and d['objects']=={v:[v+'_1'] for v in scene.objects}
                     and d['initial_state']==[['on',v+'_1',table+'_slot_'+v] for v in scene.objects]
                     and d['goal_state']==m['predicates'] and ' '.join(d['language_instruction'])==m['instruction']
                     and d['obj_of_interest']==[q for _,x,y in m['predicates'] for q in (x,y.removesuffix('_contain_region'))],
                     'native request drift')
                regions = d['regions']
                need(len(regions)==7 and all(regions[v+'_1_contain_region']['target']==v+'_1' for v in DEST),
                     'wrong container')
                for v,xy in m['slots_mm'].items():
                    reg = regions[table+'_slot_'+v]
                    need(reg['ranges']==[rectangle(table,*xy)] and reg['target']==table,'native slot drift')
                n += 1
    return dict(plan=pin,parser=sha(PARSER.read_bytes().replace(b'\r\n',b'\n')),bddl=metadata.version('bddl'),
                parsed=n,physical_trials=0,policy_calls=0)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--native',action='store_true')
    arg = ap.parse_args()
    if arg.freeze:
        save(HERE/'plan.json',schedule())
    plan,pin = locked()
    print(pin,len(plan['jobs']),Counter(plan['prior_surfaces'].values()))
    if arg.native:
        proof = native()
        need(proof['bddl']=='1.0.1' and proof['parsed']==360,'unexpected parser')
        if arg.freeze:
            save(HERE/'native.json',proof)
        need(read(HERE/'native.json')==proof,'unregistered parser evidence')
        print(proof)
