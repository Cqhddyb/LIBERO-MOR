"""Headless, fixed tapes only. No camera, new model calls or execution by default."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import delay426 as d
from delay426 import HERE,canonical,digest,h,need,read,save,sha,source,valid

PIN = 'e4ff37a941512595a7a77ed2fae092096356e1986efe09226ac4789e03346f03'


def release(plan,phase):
    need(digest(plan)==PIN and phase in d.clocks.PHASES,'unregistered schedule')
    prior = digest(read(HERE/'pilot.seal.json')) if phase=='rest' else None
    return dict(plan=PIN,runner=source(Path(__file__)),phase=phase,prior=prior,subset=digest(plan['phases'][phase]))


def receipts(job,ref,unit):
    m = unit['motion']
    need(set(unit)=={'motion','wall_ns','replay_ns','replayed'} and
         set(m)=={'start','key','commands','states','raw','signals','sim_us','delivered'} and
         m['key']==job['key'] and m['commands']==job['commands'] and valid(m['raw']) and valid(m['states']) and
         m['start']==digest(ref['start']['screen']['start']) and m['sim_us']==14_000_000 and
         type(m['sim_us']) is int and digest(m)==unit['replayed'] and
         all(type(unit[k]) is int and 0<unit[k]<ref['start']['wall_limit_ns'] for k in ('wall_ns','replay_ns')),
         'incorrect reset, physical clock, measured tape or replay')
    need(len(m['delivered'])==14 and all(map(valid,m['delivered'])) and
         m['delivered'][:8]==[b['applied'] for b in ref['trace']['blocks'][:8]] and
         canonical(m['signals'][:160])==canonical(ref['record']['signals'][:160]),'prefix drift')
    a,b = h.pairs.judge(ref['start'],job['side'],m['signals'])
    return dict(key=job['key'],pair=job['pair'],side=job['side'],condition=job['condition'],mode=job['wait'],
                blocked=job['ticks'],after=120-job['ticks'],before=ref['original'],prior_rescue=ref['rescue'],
                strict=a['strict'],low_impact=a['low_impact'],nominal=a['nominal20'],opposite=b['strict'],
                protected=a['first_other'] is not None,touched=a['first_target'] is not None,
                in_contact_at_fork=bool(m['signals'][159][12]&4),ever_lost=a['ever_lost'],
                wall_ns=unit['wall_ns'],replay_ns=unit['replay_ns'])


def stats(rr):
    ids = {r['pair'] for r in rr}
    idx = {(r['pair'],r['side']):r for r in rr}
    need(len(idx)==len(rr)==len(ids)*2 and set(idx)=={(i,j) for i in ids for j in (0,1)},'incomplete pair')
    before = [r for r in rr if r['before']]
    rescue = [r for r in rr if r['prior_rescue'] is True]
    return dict(n=len(rr),both=[sum(all(idx[s,j]['strict'] for j in (0,1)) for s in ids),len(ids)],
                before=len(before),retained=sum(r['strict'] for r in before),lost=sum(not r['strict'] for r in before),
                gained=sum(not r['before'] and r['strict'] for r in rr),
                original_rescues_retained=[sum(r['strict'] for r in rescue),len(rescue)] if rescue else None,
                holds=dict(Counter(str(r['blocked']) for r in rr)),no_followup=sum(r['after']==0 for r in rr),
                **{k:sum(r[k] for r in rr) for k in ('strict','low_impact','nominal','opposite','protected','touched',
                                                    'in_contact_at_fork','ever_lost','wall_ns','replay_ns')})


def summarize(rows):
    need(rows and len({r['key'] for r in rows})==len(rows),'duplicate commands')
    cells = {}
    cohort = {}
    for cond in d.live.SKILLS:
        for mode in d.MODES:
            sub = [r for r in rows if r['condition']==cond and r['mode']==mode]
            cells[cond+'_'+mode] = stats(sub)
            cohort[cond,mode] = {(r['pair'],r['side']):(r['before'],r['prior_rescue']) for r in sub}
    first = cohort['clean','worker']
    need(len(first)*4==len(rows) and all(set(keys)==set(first) for keys in cohort.values()) and
         all(cohort[k,'worker']==cohort[k,'exchange'] for k in d.live.SKILLS),'misaligned cells')
    return dict(scope='single-feedback-delay-with-fixed-tail',online=False,pace_score=None,plan=PIN,
                episodes=len(rows),new_model_calls=0,ticks=280*len(rows),replays=len(rows),cells=cells,rows=rows)


def assess(plan,phase,refs,ev):
    ticket = release(plan,phase)
    need(read(HERE/(phase+'.release.json'))==ticket and set(ev)=={'ticket','units'} and
         ev['ticket']==digest(ticket),'unapproved evidence')
    return summarize([receipts(j,refs[j['source']],unit) for j,unit in
                      zip(plan['phases'][phase],ev['units'],strict=True)])


def check(plan,phase,refs):
    blob = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    ev = json.loads(blob)
    need(blob==(canonical(ev)+'\n').encode('ascii'),'changed encoding')
    report = assess(plan,phase,refs,ev)
    need(read(HERE/(phase+'.seal.json'))==dict(evidence=digest(ev),report=digest(report)),'bad phase seal')
    return report


def resources(store):
    import ctypes
    import shutil
    mem = (ctypes.c_uint64*8)()
    mem[0] = ctypes.sizeof(mem)
    need(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and
         mem[2]>8*2**30 and shutil.disk_usage(store).free>20*2**30 and not (store/'STOP').exists(),
         'stopped or insufficient host capacity')


def private_check(plan,phase,refs,store):
    resources(store)
    ticket = release(plan,phase)
    root = store/('delay-'+digest(ticket))
    need(not root.exists() and not (HERE/(phase+'.seal.json')).exists() and not (HERE/(phase+'.json.gz')).exists()
         and d.private(refs,store)==plan,'spent or private material changed')
    d.fresh(store,refs,plan['phases'][phase])
    return ticket,root


def actual(folder,start,job,commands):
    import numpy as np
    import vla_diag_pair_runtime as rt
    need(read(folder/'issued.spent')==folder.name==job['key'],'unissued control')
    with rt.scene(folder,start,job,False) as (monitor,_,initial):
        record,delivered,ns = rt.sim.execute(monitor,initial,job['key'],None,np.frombuffer(commands,'<f4').reshape(280,7))
    raw = delivered.tobytes()
    need(raw==commands and record['commands']==sha(commands),'delivery differs from registered intervention')
    with (folder/'applied.bin').open('xb') as out:
        out.write(raw)
    record['delivered'] = [sha(raw[i:i+560]) for i in range(0,len(raw),560)]
    return dict(motion=record,wall_ns=ns)


def run(plan,phase,refs,store):
    import vla_diag_pair_runtime as rt
    store = store.resolve(strict=True)
    ticket,root = private_check(plan,phase,refs,store)
    need(ticket==read(HERE/(phase+'.release.json')),'unsigned release')
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    root.mkdir(exist_ok=False)
    save(root/'issued.spent',ticket)
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                initargs=(root,rt.sim.locked()))
    ev = dict(ticket=digest(ticket),units=[])
    with ProcessPoolExecutor(**opts) as main, ProcessPoolExecutor(**opts) as replay:
        for j in plan['phases'][phase]:
            resources(store)
            need(release(plan,phase)==ticket,'runner drift')
            ref = refs[j['source']]
            job = dict(ref['job'],key=j['key'])
            data = d.shift(d.tape(store,ref),j['ticks'])
            need(sha(data)==j['commands'],'wrong commands')
            folder = rt.reserve(store,j['key'])
            save(folder/'issued.spent',j['key'])
            args = (folder,ref['start'],job)
            first,measured = main.submit(rt.once,plan['host'],actual,*args,data).result()
            save(folder/'measured.json',measured)
            expected = dict(motion=digest(measured['motion']),commands=j['commands'])
            resources(store)
            save(folder/'replay.spent',expected)
            second,confirmed = replay.submit(rt.once,plan['host'],rt.replay,*args,expected,20).result()
            need(first!=second,'shared worker')
            unit = dict(measured,**confirmed)
            receipts(j,ref,unit)
            save(folder/'verified.json',unit)
            ev['units'].append(unit)
            print('verified',j['pair'],j['side'],j['condition'],j['wait'],flush=True)
    report = assess(plan,phase,refs,ev)
    save(root/'evidence.json',ev)
    save(root/'result.json',report)
    print('closed',len(ev['units']),digest(ev))


def publish(plan,phase,refs,store):
    ticket = release(plan,phase)
    root = store/('delay-'+digest(ticket))
    need(read(root/'issued.spent')==ticket and d.private(refs,store)==plan,'bad issuance or sources')
    ev = read(root/'evidence.json')
    report = assess(plan,phase,refs,ev)
    need(canonical(report)==canonical(read(root/'result.json')),'wrong private report')
    for j,unit in zip(plan['phases'][phase],ev['units'],strict=True):
        folder = store/j['key']
        ref = refs[j['source']]
        raw = (folder/'applied.bin').read_bytes()
        need(read(folder/'issued.spent')==j['key'] and read(folder/'verified.json')==unit and
             read(folder/'measured.json')==dict(motion=unit['motion'],wall_ns=unit['wall_ns']) and
             read(folder/'replay.spent')==dict(motion=unit['replayed'],commands=j['commands']) and
             sha((folder/'input.bddl').read_bytes())==ref['job']['bddl'] and raw==d.shift(d.tape(store,ref),j['ticks'])
             and [sha(raw[i:i+560]) for i in range(0,len(raw),560)]==unit['motion']['delivered'],'wrong stored proof')
    raw = (canonical(ev)+'\n').encode('ascii')
    need(not any(k in raw for k in (b'@',b'D:/',b'/data/',b'.bin',b'GPU-')),'private data')
    with (HERE/(phase+'.json.gz')).open('xb') as out:
        out.write(gzip.compress(raw,mtime=0))
    save(HERE/(phase+'.seal.json'),dict(evidence=digest(ev),report=digest(report)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    op = cli.add_mutually_exclusive_group(required=True)
    for action in ('release','issue','publish'):
        op.add_argument('--'+action,choices=d.clocks.PHASES)
    op.add_argument('--verify',choices=('pilot','both'))
    cli.add_argument('--store',type=Path)
    args = cli.parse_args()
    refs = d.sources(args.archive)
    plan = d.opened(refs)
    phase = args.release or args.issue or args.publish or args.verify
    prior = check(plan,'pilot',refs) if phase in ('rest','both') else None
    if args.release:
        ticket,_ = private_check(plan,phase,refs,args.store)
        save(HERE/(phase+'.release.json'),ticket)
        print('release',digest(ticket))
    elif args.issue:
        run(plan,phase,refs,args.store)
    else:
        if args.publish:
            publish(plan,phase,refs,args.store)
        report = check(plan,'rest' if prior else 'pilot',refs)
        if prior:
            report = summarize(prior['rows']+report['rows'])
        print(digest(report),canonical(report['cells']))
