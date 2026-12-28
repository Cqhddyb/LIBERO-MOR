"""Freeze witnessed source starts, verify each generated BDDL and bind its new semantic ID."""
import argparse
from functools import lru_cache
from importlib import metadata, util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-189-atlas-low-robot-witness'))
import card189 as prior
from card189 import encode, g, need, read, save, sha, w, r
from bank_audit import bank, parse
import vla_diag_atlas_pack as pack

VERSION = 'atlas-two-in-one-witness-v1'
WITNESS = '1f7f55ed146514ae24f4b827c9913895837cd5133cfffc6bc8ceb790b214750c'


def compile_job(slot):
    s = g.scene(slot)
    z = pack.scene(s.id)
    m,text = z.compile()
    ref,_ = s.compile(0,'ap-br')
    need(m['scene_id']==s.id and m['seed']==ref['seed'] and m['start_id']==ref['start_id'] and
         z.objects==s.objects and z.physical(0)==s.physical(0) and
         m['physical_sha256']==ref['physical_sha256']==sha(text.split('  (:language')[0].encode()),'changed reset')
    words = f'put both the {bank.label(s.a)} and the {bank.label(s.b)} in the {bank.label(s.receiver)}'
    atoms = [s.detail(a)['predicates'][0] for a in ('ar','br')]
    expected = [bank.inst(name) for name in (s.a,s.b,s.receiver)]
    fields = parse(text)
    need(fields[':obj_of_interest']==expected and ' '.join(fields[':language'])==words==m['instruction']
         and fields[':goal']==[['And',*atoms]] and m['predicates']==atoms and m['goal']==pack.GOAL and
         m['semantic_id']==sha(encode(sorted(atoms))) and m['bddl_sha256']==sha(text.encode()),'misbound objective')
    return m,text


def schedule():
    source = prior.check()
    need(sha(encode(source))==WITNESS,'earlier evidence changed')
    eligible = sorted(source['summary']['eligible_slots'])
    earlier = r.locked()[0]
    first = [k for k in eligible if (g.scene(k).a,g.scene(k).b)==r.DEV]
    need(len(first)==4 and len(eligible)==82 and len(set(first))==4,'wrong source set')
    jobs = []
    for k in first+[k for k in eligible if k not in first]:
        m,_ = compile_job(k)
        a,b = [j for j in earlier if j['slot']==k]
        need(a['end']==b['end'] and a['trace']==b['trace'] and a['seed']==b['seed']==m['seed'] and
             a['start']==b['start']==m['start_id'],'history drift')
        key = sha(encode([VERSION,m['request_id'],m['bddl_sha256'],a['trace'],a['end'],w.STEPS]))
        jobs.append(dict(slot=k,key=key,scene=m['scene_id'],request=m['request_id'],semantic=m['semantic_id'],
                         seed=m['seed'],start=m['start_id'],bddl=m['bddl_sha256'],trace=a['trace'],end=a['end']))
    for field in ('start','scene','key','bddl','request','end','seed'):
        need(len({j[field] for j in jobs})==82,'duplicated '+field)
    old = {s.detail(v)['semantic_id'] for s in bank.SCENES.values() for v in bank.ASSIGNMENTS}
    new = {j['semantic'] for j in jobs}
    need(len(old)==210 and len(new)==61 and not old&new,'not a new semantic set')
    for field in ('bddl','request','key'):
        need(not {j[field] for j in jobs}&{j[field] for j in earlier},'old job reused')
    return dict(schema=VERSION,source=WITNESS,assets=read(g.HERE/'plan.json')['assets'],goal=pack.GOAL,
                ticks=w.STEPS,hz=20,pilot=4,offsets_mm=dict(basket=[28,28],wooden_tray=[60]),jobs=jobs)


@lru_cache(None)
def locked():
    d = read(HERE/'plan.json')
    need(encode(schedule())==encode(d),'changed packing roster')
    return d['jobs'],sha(encode(d))


def native():
    path = g.p.ROOT/'libero/libero/envs/bddl_utils.py'
    spec = util.spec_from_file_location('parser221',path)
    parser = util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    jobs,plan = locked()
    with TemporaryDirectory() as root:
        bddl = Path(root)/'joint.bddl'
        for j in jobs:
            s = g.scene(j['slot'])
            m,text = compile_job(j['slot'])
            bddl.write_bytes(text.encode())
            d = parser.robosuite_parse_problem(str(bddl))
            need(d['goal_state']==m['predicates'] and ' '.join(d['language_instruction'])==m['instruction'] and
                 d['obj_of_interest']==[bank.inst(v) for v in (s.a,s.b,s.receiver)] and
                 d['objects']=={name:[bank.inst(name)] for name in s.objects} and
                 d['problem_name']=='libero_'+s.arena+'_manipulation' and d['fixtures']=={s.arena:[s.arena]} and
                 d['initial_state']==[['on',bank.inst(name),s.arena+'_slot_'+name] for name in s.objects] and
                 d['regions'][bank.inst(s.receiver)+'_contain_region']['target']==bank.inst(s.receiver),'parse failure')
    return dict(roster=plan,parser=sha(path.read_bytes().replace(b'\r\n',b'\n')),bddl=metadata.version('bddl'),
                parsed=len(jobs),distinct_predicate_sets=len({j['semantic'] for j in jobs}),new_scenes=0,policy_calls=0)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--native',action='store_true')
    a = ap.parse_args()
    if a.freeze:
        save(HERE/'plan.json',schedule())
    jobs,plan = locked()
    print(plan,len(jobs),len({j['semantic'] for j in jobs}))
    if a.native:
        proof = native()
        print(proof)
        save(HERE/'native.json',proof)
