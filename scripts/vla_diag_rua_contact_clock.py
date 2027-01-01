"""Opt-in continuous-clock evaluation of one complete Atlas contact quartet per registration."""
import argparse
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0,str(SCRIPTS))
import vla_diag_contact_host as contact
from vla_diag_pair_host import canonical, digest, need, read, save, sha, source, valid
from vla_diag_rua_tick_audit import N, LIMIT, SPAN, audit, integer

VERSION = 'rua-contact-continuous-v1'


def register(cat, quartet, upper, skill, config, chunk, check_asset=False):
    # Keep exactly the original lockstep identities. A second mode is not a retry ticket.
    native = contact.freeze(cat,[quartet],upper,skill,config,chunk)
    need(type(check_asset) is bool and len(native['jobs']) == 4, 'need one quartet')
    code = {k: source(SCRIPTS/('vla_diag_rua_'+k+'.py')) for k in (
        'contact_clock','contact_clock_runtime','tick_audit','physical_clock','timed_receiver',
        'host_jitter','stream_clock')}
    return dict(version=VERSION, native=native, check_asset=check_asset, sources=code)


def locked(cat, plan, pin):
    need(digest(plan)==pin, 'wrong independent plan commitment')
    q, = plan['native']['ids']
    reference = register(cat,q,**plan['native']['actor'],check_asset=plan['check_asset'])
    need(canonical(reference)==canonical(plan), 'changed host, schedule, actor or release')
    start, = contact.pairs.select(cat,[q])
    return start


def check_one(start, actor, job, unit):
    t, m = unit['trace'], unit['motion']
    h = actor['chunk']
    need(set(unit)=={'trace','motion','key','replayed','replay_ns','setup_ns','received'} and
         job['key']==unit['key']==m['key'] and job['screen']==t['screen']==digest(start['screen']) and
         m['start']==digest(start['screen']['start']) and m['commands']==t['commands'] and
         integer(m['sim_us']) and m['sim_us']*1000==SPAN and
         len(m['delivered'])==N//h and all(map(valid,[m['raw'],m['states'],*m['delivered']])) and
         unit['replayed']==digest(m) and integer(unit['replay_ns']) and 0<unit['replay_ns']<LIMIT and
         integer(unit['setup_ns']) and unit['setup_ns']>0, 'unverified physical record')
    stats = audit(t,h,actor['skill'] is not None)
    rows = t['rows']
    need([rows[0][k] for k in ('front','wrist')]==[start['screen']['rgb'][k]
         for k in ('agentview','robot0_eye_in_hand')], 'first view changed')
    need(unit['received']==dict(upper=[r['packet'] for r in rows if r['writer']!='unasked'],
                               skill=[r['packet'] for r in rows if r['writer']=='skill']), 'worker packet mismatch')
    grade = contact.judge(m['signals'],job['role'])
    direct = [r['first']+1 for r in rows if r['count'] and r['writer']=='direct']
    ends = [g['end'] for g in t['grants']]
    stats.update(setup_ns=unit['setup_ns'],replay_ns=unit['replay_ns'],
                 first_direct=direct[0] if direct else None,
                 returned_touch_ticks=[k for k in ends if m['signals'][k-1][12]],
                 returned_with_budget=sum(k<N for k in ends),
                 wall_minus_sim_ns=stats['loop_ns']-SPAN, ipc_wait_ns=stats['upper_ns']+stats['skill_ns'])
    return dict(quartet=start['id'],room=start['room'],role=job['role'],key=job['key'],
                meaning=start['meanings'][job['role']],grade=grade,clock=stats)


def verify(cat, plan, pin, doc, seal):
    start = locked(cat, plan, pin)
    need(digest(doc)==seal and set(doc)=={'plan','units'} and doc['plan']==pin and
         type(doc['units']) is list and len(doc['units'])==4, 'wrong seal, mixed batch or incomplete quartet')
    native = plan['native']
    rows = [check_one(start,native['actor'],j,u) for j,u in zip(native['jobs'],doc['units'],strict=True)]
    return dict(version=VERSION, certified=False, pin=pin, seal=seal, card=contact.summarize(rows), rows=rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest='command', required=True)
    f,p,r,s = (subs.add_parser(name) for name in ('freeze','preflight','run','score'))
    f.add_argument('--quartet',required=True)
    f.add_argument('--chunk',type=int,required=True)
    f.add_argument('--config',required=True,help='external policy commitment; if --asset is given, its SHA-256')
    for sub in (f,p,r,s):
        sub.add_argument('--plan',type=Path,required=True)
    for sub in (f,p,r):
        sub.add_argument('--upper',type=Path,required=True)
        sub.add_argument('--skill',type=Path)
        sub.add_argument('--asset',type=Path)
    for sub in (p,r):
        sub.add_argument('--store',type=Path,required=True)
    for sub in (p,r,s):
        sub.add_argument('--pin',required=True)
    s.add_argument('--evidence',type=Path,required=True)
    s.add_argument('--seal',required=True)
    a = cli.parse_args()
    cat = contact.catalog()
    if a.command=='score':
        doc = contact.ref.read(a.evidence)
        print(canonical(verify(cat,read(a.plan),a.pin,doc,a.seal)))
        return
    import vla_diag_rua_contact_clock_runtime as runtime
    files = (a.upper,a.skill,a.asset)
    if a.command=='freeze':
        plan = register(cat,a.quartet,source(a.upper),source(a.skill) if a.skill else None,
                        a.config,a.chunk,a.asset is not None)
        runtime.files_ok(plan,*files)
        save(a.plan,plan)
        print('plan',digest(plan),'requests',len(plan['native']['jobs']))
        return
    plan = read(a.plan)
    store = a.store.resolve(strict=True)
    start = locked(cat,plan,a.pin)
    runtime.preflight(store,plan,a.pin,files)
    if a.command=='preflight':
        print('fresh',a.pin,'quartet',start['id'])
        return
    runtime.dispatch(cat,start,plan,a.pin,store,files)


if __name__=='__main__':
    main()
