"""Bind new Atlas starts to 281 without changing scene semantics or sampling seeds."""
from functools import lru_cache
from importlib import util, metadata
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-281-atlas-square-cameras'))
import run281 as old
from run281 import need,read,save,encode,sha,cpu,check,source
from run270 import p
import vla_diag_rua_square_swap as api


def compare(s,g):
    ref = api.square.SCENES[s.id]
    prior,original = ref.compile(0,g)
    m,text = s.compile(0,g)
    old_prefix,task = original.split('  (:language')
    prefix,changed = text.split('  (:language')
    need(task==changed and old_prefix!=prefix and m['physical_sha256']==sha(prefix.encode()) and
         m['bddl_sha256']==sha(text.encode()) and m['start_id']!=prior['start_id'] and
         m['request_id']==m['start_id']+'--'+g,'goal drift or reused receipt')
    mutable = {'physical_sha256','bddl_sha256','slots_mm','start_id','scene_task_id','request_id','schema'}
    need(set(m)==set(prior) and all(m[k]==prior[k] for k in m.keys()-mutable),'changed task')
    a,b,*rest = s.objects
    swap = {a:b,b:a}
    slots = {o:prior['slots_mm'][swap.get(o,o)] for o in s.objects}
    need(slots==m['slots_mm'] and slots[a]!=slots[b],'changed non-target slot')
    # Only two sampling-range lines may change. Check tags, owners and exact coordinates.
    before,after = map(p.parse,(original,text))
    table = p.ROOMS[s.arena][1]
    for idx,o in enumerate((a,b)):
        tag,owner,bounds = after[':regions'][idx]
        need(tag=='slot_'+o and owner==[':target',table] and bounds==before[':regions'][1-idx][2]
             and list(map(float,bounds[1][0]))==p.rectangle(table,*slots[o]),'wrong target range')
    after[':regions'][0][2],after[':regions'][1][2] = after[':regions'][1][2],after[':regions'][0][2]
    need(before==after,'not a pure physical swap')
    return m,text


@lru_cache(None)
def build():
    groups,pilot = old.registry()
    prior,_ = p.reference()
    for item in cpu.roster():
        prior['start_id'].add(item['start_id'])
        prior['physical_sha256'].add(item['physical_sha256'])
        for g in api.square.GOALS:
            ref,_ = api.square.SCENES[item['scene']].compile(0,g)
            for k in ('request_id','bddl_sha256'):
                prior[k].add(ref[k])
    jobs = []
    for slot,entries in sorted(groups.items()):
        for j in entries:
            scene = api.SCENES[j['scene']]
            m,text = compare(scene,j['goal'])
            need(m['seed']==j['seed'] and m['semantic_id']==j['semantic'] and m['arena']==j['room'],'unmatched pair')
            data = {k:m[k] for k in ('seed','start_id','physical_sha256','request_id','bddl_sha256')}
            row = dict(data,metadata=sha(encode(m)),reference=j['key'],scene=scene.id,slot=slot,room=scene.arena,
                       goal=j['goal'],semantic=j['semantic'])
            jobs.append(dict(row,key=check.pin([api.VERSION,check.PLAN,row])))
    for k,n in [('start_id',151),('physical_sha256',151),('request_id',604),('bddl_sha256',604)]:
        ids = {j[k] for j in jobs}
        need(len(ids)==n and not ids & prior[k],'duplicate '+k)
    need(len({j['semantic'] for j in jobs})==172 and len({j['key'] for j in jobs})==len(jobs)==604,
         'wrong number of meanings or requests')
    return dict(profile=api.VERSION,parent=check.PLAN,minimum_gap=api.MIN_GAP,
                floor=check.MINIMUM,pilot=pilot,jobs=jobs)


def native():
    spec = util.spec_from_file_location('parser282',p.PARSER)
    parser = util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    plan = build()
    with TemporaryDirectory() as directory:
        file = Path(directory)/'episode.bddl'
        for j in plan['jobs']:
            s = api.SCENES[j['scene']]
            m,text = compare(s,j['goal'])
            file.write_bytes(text.encode())
            d = parser.robosuite_parse_problem(str(file))
            stem,table,fixture,_ = p.ROOMS[s.arena]
            need(d['problem_name']==stem and d['fixtures']=={fixture:[table]} and
                 d['objects']=={o:[o+'_1'] for o in s.objects} and d['goal_state']==m['predicates'] and
                 d['initial_state']==[['on',o+'_1',table+'_slot_'+o] for o in s.objects] and
                 d['obj_of_interest']==p.parse(text)[':obj_of_interest'] and
                 ' '.join(d['language_instruction'])==m['instruction'],'native parser changed task')
            regions = d['regions']
            need(len(regions)==7 and all(regions[v+'_1_contain_region']['target']==v+'_1' for v in p.DEST),
                 'wrong container')
            for obj,xy in m['slots_mm'].items():
                r = regions[table+'_slot_'+obj]
                need(r['ranges']==[p.rectangle(table,*xy)] and r['target']==table,'wrong slot')
    need(metadata.version('bddl')=='1.0.1','wrong grammar')
    return check.pin(plan),len(plan['jobs'])


if __name__=='__main__':
    need(len(sys.argv)==1,'no deployment or execution here')
    print(check.pin(build()),len(build()['jobs']))
