"""One CPU-only motion witness per sorting request. No dependence on rendered views."""
from collections import Counter
from functools import lru_cache
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/n) for n in ('codex-264-atlas-tabletop-sorting','codex-226-atlas-two-bin-witness')]
import views264 as source
from views264 import cpu, encode, need, p, read, save, sha
import run226 as previous
from run226 import judge, w, bank, r

SCHEMA = 'atlas-table-witness-v1'
PARENT = '101c0ab00208ca424c3028fe64d3ee13fac18f642d91b94e1f52d852fae86103'
FIRST = 8


def vocabulary(s):
    """The frozen event counter uses only body names and goal assignments, not the surface.

    Prove both allowed vocabularies equivalent. Never use this key in a reset or trial.
    """
    need(s.id in p.tables.SCENES and s is p.tables.SCENES[s.id],'unregistered tabletop scene')
    refs = [judge.bins.SortingScene(room,s.a,s.b) for room in judge.bins.TABLES]
    for ref in refs:
        need(ref.id!=s.id and ref.id in judge.bins.SCENES and s.objects==ref.objects and
             all(s.detail(k)==ref.detail(k) and s.assignments(k)==ref.assignments(k) for k in p.GOALS),
             'different target or receiver vocabulary')
    return refs[0].id


def build():
    for name,digest in r.LOCK.items():
        need(sha((r.OLD/name).read_bytes().replace(b'\r\n',b'\n'))==digest,'changed geometry controller')
    docs = source.physical()
    need(source.PARENT==PARENT and docs['passed'][:4]==list(range(4)) and
         docs['passed']==[i for i in range(180) if i not in (54,62,69,75,80)] and
         w.STEPS==judge.HORIZON==560 and p.GOALS==w.BRANCHES==judge.bins.BRANCHES and
         tuple(w.pc.ATOMS)==judge.ATOMS,'changed surface or event protocol')
    controller = sha(encode(r.LOCK))
    jobs = []
    for slot in docs['passed']:
        ref,s = docs['rows'][slot],cpu.scene(slot)
        vocabulary(s)
        need(not cpu.inspect(ref),'excluded physical start')
        tasks = cpu.roster()[slot]['tasks']
        for k,(goal,t) in enumerate(zip(p.GOALS,tasks,strict=True)):
            m,text = s.compile(0,goal)
            need(t=={key:m[key] for key in t} and m['bddl_sha256']==sha(text.encode()) and
                 ref['ticket']['start']==m['start_id'],'wrong physical request')
            state = ref['branches'][k]['state']
            job = dict(slot=slot,scene=s.id,start=m['start_id'],seed=m['seed'],goal=goal,
                       request=m['request_id'],semantic=m['semantic_id'],bddl=m['bddl_sha256'],
                       reset=sha(encode(ref['branches'][k])),trace=state['trace'],end=state['end'])
            jobs.append(dict(job,key=sha(encode([SCHEMA,PARENT,controller,w.RULE,w.pc.VERSION,job,560]))))
    before = read(previous.HERE/'plan.json')
    need(sha(encode(before))==previous.PLAN,'old control roster drift')
    for key in ('key','request','bddl'):
        ids = {v[key] for v in jobs}
        need(len(ids)==350 and not ids.intersection(v[key] for v in before['jobs']),'repeated '+key)
    for key,n in [('scene',175),('trace',175),('start',175),('semantic',90)]:
        need(len({v[key] for v in jobs})==n,'wrong '+key+' count')
    return dict(schema=SCHEMA,source=PARENT,controller=controller,steps=560,hz=20,pilot=FIRST,jobs=jobs)


@lru_cache(None)
def locked():
    data = build()
    body = encode(data)
    need(gzip.decompress((HERE/'plan.json.gz').read_bytes())==body+b'\n','roster mismatch')
    return data['jobs'],sha(body)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        raw = encode(build())+b'\n'
        with (HERE/'plan.json.gz').open('xb') as out:
            out.write(gzip.compress(raw,mtime=0))
    else:
        need(len(sys.argv)==1,'only --freeze for initial registration')
    jobs,stamp = locked()
    print(stamp,len(jobs),Counter(cpu.scene(j['slot']).arena for j in jobs))
