"""Bind only the two missing cells to the admitted CPU starts, before any motion."""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
from importlib import metadata, util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-267-atlas-tabletop-witness'))
import run267 as old
from run267 import bank, cpu, encode, need, p, read, save, sha, source, w, previous, judge
import vla_diag_atlas_destination_square as square

FIRST = 8
SHARED = ('ap-bp', 'ar-br')
SCHEDULE = 'square-common-bin-control-v1'
LEDGER = '12ef33c54538b8b08001cedb36c3faef543802de58ceae0133676e50296064c8'


def check(s, goal, m, text):
    orig = p.tables.SCENES[s.id]
    need(goal in SHARED and orig.objects == s.objects, 'wrong request')
    receiver = 'wooden_tray' if goal == 'ap-bp' else 'basket'
    target = receiver+'_1'
    preds = [['in', obj+'_1', target+'_contain_region'] for obj in (s.a, s.b)]
    words = 'put '+' and '.join('the '+x.removeprefix('akita_').replace('_',' ')+' in the '+receiver.replace('_',' ')
                               for x in (s.a,s.b))
    d = p.parse(text)
    prefix = orig.physical(0)
    base, _ = orig.compile(0, 'ap-br')
    expected = dict(base, schema='atlas-destination-square-v1', request_id=base['start_id']+'--'+goal,
                    scene_task_id=s.id+'--'+goal, goal=goal, predicates=preds, instruction=words,
                    semantic_id=sha(encode(sorted(preds))), bddl_sha256=sha(text.encode()))
    need(encode(expected)==encode(m) and text.split('  (:language')[0]==prefix and
         d[':goal']==[['And',*preds]] and d[':obj_of_interest']==[s.a+'_1',target,s.b+'_1'] and
         ' '.join(d[':language'])==words, 'invalid task or physical prefix')


def build():
    earlier, old_pin = old.plan.locked()
    need(old_pin==old.PLAN and SHARED==square.SHARED and square.SPLIT==p.GOALS, 'parent drift')
    seen, _ = p.reference()
    refs = source.physical()
    jobs = []
    for group,slot in enumerate(refs['passed']):
        s = square.SCENES[cpu.scene(slot).id]
        branches = refs['rows'][slot]['branches']
        need(encode(branches[0])==encode(branches[1]), 'unequal full reset evidence')
        for goal in p.GOALS:
            need(s.compile(0,goal)==cpu.scene(slot).compile(0,goal), 'changed old task')
        for k,goal in enumerate(SHARED):
            m,text = s.compile(0,goal)
            check(s,goal,m,text)
            ref = earlier[2*group+k]
            need(ref['scene']==s.id and ref['slot']==slot and ref['start']==m['start_id'] and
                 ref['seed']==m['seed'] and ref['reset']==sha(encode(branches[k])), 'old reset drift')
            core = {a:ref[a] for a in ('slot','scene','start','seed','reset','trace','end')}
            row = dict(core,goal=goal,request=m['request_id'],semantic=m['semantic_id'],bddl=m['bddl_sha256'])
            key = sha(encode([SCHEDULE,old_pin,source.PARENT,560,row]))
            jobs.append(dict(row,key=key))
    for field,prior in [('request','request_id'),('bddl','bddl_sha256'),('key',None)]:
        ids = {j[field] for j in jobs}
        need(len(jobs)==len(ids)==350 and ids.isdisjoint(j[field] for j in earlier), 'repeated '+field)
        if prior:
            need(ids.isdisjoint(seen[prior]) and ids.isdisjoint(t[prior] for r in cpu.roster() for t in r['tasks']),
                 'already registered '+field)
    need(len({j['semantic'] for j in jobs})==90 and len({j['start'] for j in jobs})==175, 'coverage drift')
    return dict(schema=SCHEDULE,parent=old_pin,reset=source.PARENT,steps=560,hz=20,pilot=FIRST,jobs=jobs)


@lru_cache(None)
def locked():
    plan = build()
    body = encode(plan)
    need(gzip.decompress((HERE/'plan.json.gz').read_bytes())==body+b'\n', 'unbound roster')
    return plan['jobs'],sha(body)


def native():
    spec = util.spec_from_file_location('parser270',p.PARSER)
    reader = util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    jobs,pin = locked()
    parsed = 0
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'request.bddl'
        for j in jobs:
            s = square.SCENES[j['scene']]
            m,text = s.compile(0,j['goal'])
            path.write_bytes(text.encode())
            d = reader.robosuite_parse_problem(str(path))
            stem,table,fixture,_ = p.ROOMS[s.arena]
            need(d['problem_name']==stem and d['fixtures']=={fixture:[table]} and
                 d['objects']=={v:[v+'_1'] for v in s.objects} and
                 d['initial_state']==[['on',v+'_1',table+'_slot_'+v] for v in s.objects] and
                 d['goal_state']==m['predicates'] and ' '.join(d['language_instruction'])==m['instruction'] and
                 d['obj_of_interest']==p.parse(text)[':obj_of_interest'], 'native task drift')
            regs = d['regions']
            need(len(regs)==7 and all(regs[v+'_1_contain_region']['target']==v+'_1' for v in p.DEST), 'bin drift')
            for obj,xy in m['slots_mm'].items():
                r = regs[table+'_slot_'+obj]
                need(r['ranges']==[p.rectangle(table,*xy)] and r['target']==table, 'changed setup')
            parsed += 1
    result = dict(plan=pin,parsed=parsed,parser=sha(p.PARSER.read_bytes().replace(b'\r\n',b'\n')),
                  bddl=metadata.version('bddl'),physical_trials=0,policy_calls=0)
    need(result==dict(read(cpu.HERE/'native.json'),plan=pin,parsed=350), 'native reader drift')
    return result


def overlap(ledger):
    need(sha(encode(ledger))==LEDGER,'different 262 census')
    jobs,pin = locked()
    measured = [r for r in ledger if r['complete']]
    need(len(measured)==1518 and len({r['semantic_id'] for r in measured})==350,'coverage drift')
    for current,before in [('request','request_id'),('bddl','bddl_sha256'),('start','start_id')]:
        need({j[current] for j in jobs}.isdisjoint(r[before] for r in ledger),'reused '+before)
    def stats(rows):
        prior = {r['semantic_id'] for r in rows}
        return dict(semantic_overlap=len(wanted & prior),new_semantics=len(wanted-prior),
                    requests_reusing_meaning=sum(j['semantic'] in prior for j in jobs))
    wanted = {j['semantic'] for j in jobs}
    before,_ = p.reference()
    return dict(plan=pin,ledger=LEDGER,requests=len(jobs),starts=175,meanings=len(wanted),
                earlier_candidates=len(wanted & before['semantic_id']),
                joint_design=stats([r for r in ledger if 'joint' in r['frames']]),
                closed=stats(measured),by_panel={k:stats([r for r in measured if r['complete']['tbd']==k])
                                               for k in ('244','245')},
                requests_by_surface=dict(Counter(square.SCENES[j['scene']].arena for j in jobs)),
                new_starts_over_parent=0,new_policy_trials=0)


if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--ledger',type=Path)
    ap.add_argument('--native',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        with (HERE/'plan.json.gz').open('xb') as out:
            out.write(gzip.compress(encode(build())+b'\n',mtime=0))
    print(locked()[1])
    if args.ledger:
        doc = overlap(read(args.ledger))
        if args.freeze:
            save(HERE/'overlap.json',doc)
        need(doc==read(HERE/'overlap.json'),'different census')
        print(doc)
    if args.native:
        proof = native()
        if args.freeze:
            save(HERE/'native.json',proof)
        need(proof==read(HERE/'native.json'),'changed parse')
        print(proof)
