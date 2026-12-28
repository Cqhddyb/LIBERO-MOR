"""Match the three actions to screened starts, protecting previously measured arms from reissue."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-201-rua-outcome-blind-holds'))
import card201 as holds
from card201 import p, old, source, read, save, sha, encode, need
import card199 as previous
import vla_diag_rua_crossover as api
import vla_diag_rua_action_panel as decisions

PREVIOUS = '78278b95b41f31f9c3a84060032fbaa5c51774cdd2974904e3bddc1c62cf0c06'
NAMES = dict(a='tbd',b='molmo')
CHUNKS = dict(a=12,b=10)
PROFILES = dict(a=p.crossover.PROFILE,b=source.molmo.PROFILE)
SHARDS = 12


@lru_cache(None)
def prior():
    card = previous.check()
    need(sha(encode(card))==PREVIOUS and card['pending']==[] and card['full_48_score'] is None,
         'previous three-way audit missing')
    jobs = {i:d for s,docs in previous.load().items() for i,d in zip(p.crossover.slots(s),docs,strict=True)}
    original = p.crossover.previous()
    return {j:dict(a=d,b=original[2*j+1],hold=original[2*j]) for j,d in jobs.items()}


def profiles():
    t,m = source.tbd.locked()[0],source.molmo.locked()[0]
    need(t['horizon']==CHUNKS['a'] and m['horizon']==CHUNKS['b'] and t['profile']==PROFILES['a'] and
         old.locked()[0]['profile']==PROFILES['b'] and t['identity']['reset_seed']==m['identity']['reset_seed'] and
         t['identity']['policy']!=m['identity']['policy'],'unmatched retry controllers')
    return {arm:dict(identity=model['identity'],profile=PROFILES[arm],chunk=CHUNKS[arm])
            for arm,model in [('a',t),('b',m)]}


def key(i,arm):
    need(arm in NAMES and i not in holds.screened_out(),'ineligible start or controller')
    t,_,m = p.task(i)
    return sha(encode(dict(mode='retry',profile=PROFILES[arm],reset=m['reset'],prefix=m['prefix'],
                           budget=280,chunk=CHUNKS[arm],instruction=t.prompt)))


def entry(i,receipt):
    t,_,m = p.task(i)
    j = m['prior_return']
    row = dict(parent=m['receipt'],prefix=m['prefix'],source=('a','b')[i%2],hold=m['hold'],
               first_input=receipt['first_input'],**{arm:key(i,arm) for arm in NAMES})
    need(receipt['parent']==row['parent'] and m['source']==NAMES[row['source']] and
         p.host.base.valid(row['first_input']),'unmatched source and sensor packet')
    if j is not None:
        history = prior()[j]
        need(history['hold']['replay']==receipt['motion'] and history['hold']['ticket']['key']==row['hold'] and
             receipt['status']=='prior_return','unmatched historical hold')
        for arm in NAMES:
            r = history[arm]
            need(r['ticket']['key']==row[arm] and r['prefix']==row['prefix'] and r['rgb']==receipt['rgb'] and
                 r['wire']['queries'][0]['input']==row['first_input'],'unmatched historical retry')
    else:
        need(receipt['status'] in ('new_hold','prior_hold'),'unregistered prior return')
    visible = dict(motion=m['receipt'],instruction=t.prompt,horizon=280,rgb=receipt['rgb'])
    return row,visible


def starts(ids):
    result = []
    for i,j in zip(ids[::2],ids[1::2],strict=True):
        a,b = p.anchor(i),p.anchor(j)
        need(i%2==0 and j==i+1 and a['goal']==b['goal'] and a['reset']==b['reset'] and
             (a['prior_return'] is None)==(b['prior_return'] is None),'incomplete source pair')
        result.append(dict(start=a['reset'],request=sha(encode([a['reset'],a['goal']])),
                           a=a['receipt'],b=b['receipt']))
    return result


def screening(doc):
    """Require the final pair ledger, not just the historical device exclusions."""
    need(doc['withheld']==holds.screened_out() and doc['quarantine']==holds.rejected() and
         doc['routes'].get('interrupted7')==holds.stop.PIN and
         doc['bindings'].get('interrupted7')==holds.stop.PREFIX and
         '7' not in doc['routes']['readbacks'], 'missing or replaced interruption')
    for i in holds.screened_out():
        row = doc['ledger'][str(i)]
        status = holds.stop.EXCLUDED.get(i, 'rejected_device' if i in holds.rejected() else 'not_issued_mate')
        need(set(row)=={'status','receipt'} and row['status']==status and
             (p.host.base.valid(row['receipt']) if status in ('rejected_device','withheld_mate') else
              row['receipt'] is None), 'changed withdrawal or inferred result')
    return [i for i in range(136) if i not in holds.screened_out()]


def assemble(doc):
    need(doc['roster']==p.locked()[1] and doc['scheduled_returns']==136 and doc['full_score'] is None and
         doc['pending']==[] and doc['sensitivity'] is not None,'hold panel not completely accounted for')
    ids = screening(doc)
    need(doc['verified_returns']==len(ids)==doc['sensitivity']['returns'] and
         len(ids)==2*doc['sensitivity']['starts'],'changed population')
    skills = profiles()
    registered = {j['key'] for j in old.locked()[0]['jobs']+p.crossover.locked()[0]['jobs']}
    arms,examples,jobs = [],[],[]
    for i in ids:
        m = p.anchor(i)
        receipt = doc['ledger'][str(i)]
        row,visible = entry(i,receipt)
        reuse = m['prior_return']
        for arm in NAMES:
            need((row[arm] in registered)==(reuse is not None),'untracked prior ticket')
            jobs.append(dict(index=i,controller=arm,key=row[arm],branch='retry',first_input=row['first_input'],
                             parent=row['parent'],rgb=visible['rgb'],hold=receipt['motion'],reuse=reuse))
        arms.append(row)
        examples.append(visible)
    plan = dict(schema=api.VERSION,policies={k:dict(profile=PROFILES[k],chunk=CHUNKS[k]) for k in NAMES},anchors=arms)
    pairs = starts(ids)
    manifest = dict(schema=decisions.UNLABELLED,returns=examples)
    need(len({j['key'] for j in jobs})==len(jobs)==2*len(ids),'duplicated retry')
    return dict(schema='rua-matched-retry-v1',screen=sha(encode(doc)),prior=PREVIOUS,profiles=skills,
                paired_pin=api.register_starts(plan,pairs),question_pin=decisions.register(manifest,unlabelled=True)[0],
                withheld=holds.screened_out(),wall_ns=p.host.base.WALL_NS,jobs=jobs),plan,pairs,manifest


@lru_cache(None)
def locked():
    roster = read(HERE/'plan.json')
    need(encode(roster)==encode(assemble(holds.check())[0]),'changed crossover registration')
    return roster,sha(encode(roster))


def slots(arm,s):
    need(arm in NAMES and type(s) is int and -1<=s<SHARDS,'unregistered controller or shard')
    groups = [j['index']//2 for j in locked()[0]['jobs'] if j['controller']==arm and j['reuse'] is None and
              j['index']%2==0]
    pairs = groups[:1] if s==-1 else groups[1+s::SHARDS]
    return [4*k+offset for k in pairs for offset in ((0,2) if arm=='a' else (1,3))]


def anchor(slot):
    need(type(slot) is int and 0<=slot<272,'invalid branch index')
    i,bit = divmod(slot,2)
    arm = ('a','b')[bit]
    m = p.anchor(i)
    need(i not in holds.screened_out() and m['prior_return'] is None,'withdrawn or already measured')
    job = next(j for j in locked()[0]['jobs'] if j['index']==i and j['controller']==arm)
    need(job['reuse'] is None and job['key']==key(i,arm) and job['parent']==m['receipt'],'invalid retry')
    return job,dict(m,rgb=job['rgb'])


def ticket(slot):
    job,_ = anchor(slot)
    return dict(roster=locked()[1],slot=slot,key=job['key'])


def check(slot,d):
    job,m = anchor(slot)
    flags = old.check_receipt(job,m,ticket(slot),d,chunk=CHUNKS[job['controller']],trial=p.task(job['index'])[0])
    need(d['wire']['queries'][0]['input']==job['first_input'],'first observation not matched')
    return flags


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',assemble(holds.check())[0])
    doc,pin = locked()
    print(pin,doc['paired_pin'],doc['question_pin'])
    for arm in NAMES:
        print(arm,[len(slots(arm,s)) for s in range(-1,SHARDS)])
