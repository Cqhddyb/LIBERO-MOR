"""All 22 original prefixes, selected independently of which placement survived."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-194-rua-ordered-learned-skills'))
import card194 as previous
from plan194 import branch, components, encode, host, need, read, save, sha
import vla_diag_rua_hold as fixed

SOURCE = 'aa370954af1a5c4440c9af275c587856c6dc476fe8a88daba59034abb4d076a1'


@lru_cache(None)
def records():
    doc = previous.check()
    need(sha(encode(doc))==SOURCE and not doc['pending'],'missing active branches')
    return {d['ticket']['slot']:d for ds in previous.load().values() for d in ds}


def schedule():
    jobs = []
    source = records()
    for i in range(22):
        t,h,parts,parent = branch(i)
        d = source[i]
        need(d['ticket']==parent and all(d['prefix'][k]==parts[0][k] for k in d['prefix']),'changed handover')
        design = dict(protocol=fixed.PROTOCOL,goal=t.goal,reset=sha(encode(h)),prefix=d['prefix'],
                      horizon=560,transition=280,chunk=10,wall_ns=host.WALL_NS)
        jobs.append(dict(key=sha(encode(design)),parent=parent['key'],receipt=d['replay'],**design))
    ids = {j['key'] for j in jobs}
    need(len(ids)==len({j['prefix']['commands'] for j in jobs})==22 and ids.isdisjoint(j['parent'] for j in jobs),
         'duplicate physical condition')
    return dict(source=SOURCE,jobs=jobs)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'changed controls')
    return plan['jobs'],sha(encode(plan))


def ticket(i):
    jobs,pin = locked()
    need(type(i) is int and 0<=i<len(jobs),'unregistered trial')
    return dict(slot=i,roster=pin,key=jobs[i]['key'])


def slots(s):
    return previous.p.slots(s)


def events(i,x):
    a,b = [x['dual']['atoms'][part['goal']] for part in branch(i)[2]]
    return dict(first_local=a[270:280]=='3'*10,first_final=a.endswith('3'*10),second_final=b.endswith('3'*10),
                uninterrupted=a[280:]=='3'*280,finger_after=any(int(c)&4 for c in a[280:]),
                predicate_final=all(int(c)&1 for c in a[-10:]),support_final=all(int(c)&2 for c in a[-10:]),
                strict=x['process']['terminal']['strict'])


def check(i,d):
    old = records()[i]
    t,_,parts,_ = branch(i)
    need(set(d)=={'ticket','wire','physical','replay','prefix'} and encode(d['ticket'])==encode(ticket(i))
         and d['prefix']==old['prefix'],'unmatched first segment')
    w,x = d['wire'],d['physical']
    need(set(w)=={'confirmed','grants','direct_blocks','elapsed_ns','commands','prefix','suffix','previous_grip','held_grip'}
         and (w['confirmed'],w['grants'],w['direct_blocks'])==(560,28,28) and type(w['elapsed_ns']) is int and
         0<w['elapsed_ns']<host.WALL_NS and w['previous_grip']==w['held_grip'] and
         all(host.valid(w[k]) for k in ('commands','suffix','held_grip')) and w['prefix']==old['prefix']['commands']
         and old['wire']['commands']!=w['commands']==x['commands_sha256'],'wrong hold receipt')
    y = old['physical']
    need(sha(encode(x))==d['replay'] and all(host.valid(x[k]) for k in ('states_sha256','end')) and
         x['actuation'] is None and x['pretrigger'] is None and x['process']['terminal']['horizon']==560 and
         x['dual']['prefix12']==y['dual']['prefix12'] and all(x['dual']['atoms'][g][:280]==col[:280]
         for g,col in y['dual']['atoms'].items()),'unbound or changed physics')
    components.audit_progress(x,t.goal,560)
    components.events(t,dict(physical=x))
    original,hold = events(i,y),events(i,x)
    need(original['first_local']==hold['first_local'],'shifted hand-back')
    return dict(active=original,hold=hold)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    print(locked()[1],len(locked()[0]),'paired holds')
