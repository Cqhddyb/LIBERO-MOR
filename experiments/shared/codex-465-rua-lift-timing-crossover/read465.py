"""No launch or private files. Verify a complete calibrated quartet against the pre-run commitments."""
import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import calibration465 as c
import pipes465 as pipes
from calibration465 import HERE, H, AT, ARMS, score, lift, pin, require, encode

SPEC = 'dce13064c5c24ccc3e2a4663b3cd8632605162176648d938fc573da62cb26697'
STATIC = 'f9a0c710413f2edd7b4f4a549a26436af3e167a0214f83f20bfe26e38f510a26'


def locked():
    start, units, _ = c.source()
    spec = lift.read(HERE/'calibration.json')
    require(pin(spec)==SPEC and spec==c.freeze(start,units,spec['calibration']) and
            pin(c.static(spec['plan']))==STATIC, 'not the frozen instrument')
    return start,units,spec


def crossing(role,reg,summary,source,session,timing):
    trace = session['control']
    calls = pipes.check_calls(reg,role,summary,trace)
    require(timing['first_writer_tick']==AT and timing['first_action_tick']==AT+1 and
            timing['arms']['adaptive']['reclaimed']==timing['arms']['adaptive']['changed']==1,
            'wrong permission or intervention')
    motion = {a:session['physical'][a]['primary'] for a in ARMS}
    for a,p in motion.items():
        planned = summary['variants'][c.variant(role,a)]
        require(p['commands']==planned['commands'] and [b['applied'] for b in p['blocks']]==planned['blocks'] and
                p['signals'][:AT]==source['signals'][:AT] and lift.load(p['signals'][AT-1],role//2),
                'incorrect tape, pre-intervention motion or load')
    rows = trace['rounds']
    for a,b in (('brain','adaptive'),('motor','fixed')):
        require(all(x['captures'][a]['channels']==x['captures'][b]['channels'] for x in rows) and
                all(motion[a][k]==motion[b][k] for k in ('signals','states','raw','blocks','commands')),
                'same writes, different observations or physics')
    a,b = motion['fixed'],motion['adaptive']
    require([x['grip'] for x in a['blocks']]==[x['grip'] for x in b['blocks']] and
            [i*H for i,(x,y) in enumerate(zip(a['blocks'],b['blocks'],strict=True)) if x['axes']!=y['axes']]==[AT]
            and a['signals'][:AT+1]==b['signals'][:AT+1], 'not a six-axis-only intervention')
    different = [x['tick']+j for x in rows for j,(f,h) in enumerate(zip(x['dispatch']['fixed']['applied'],
                          x['dispatch']['adaptive']['applied'],strict=True)) if f!=h]
    require(different==list(range(AT+1,AT+H)), 'wrong number of modified rows')
    def first(channel):
        return next((x['tick'] for x in rows if x['captures']['adaptive']['channels'][channel]!=
                     x['captures']['fixed']['channels'][channel]),None)
    return dict(role=role, fixed=c.variant(role,'fixed'), adaptive=c.variant(role,'adaptive'),
                load_height_um=source['signals'][AT-1][4*(role//2)+2], first_writer_tick=AT,
                first_action_tick=AT+1, first_different_sensor_tick=dict(zip(('front','wrist','state'),map(first,range(3)))),
                first_signal_step=next((i+1 for i,(x,y) in enumerate(zip(a['signals'],b['signals'])) if x!=y),None),
                actual_calls=len(calls), control_ns=timing['wall_ns'], exchange_ns=timing['exchange_ns'],
                camera_ns=sum(x['camera_ns'] for x in timing['arms'].values()))


def verify(ev,seal):
    start, units, spec = locked()
    plan = spec['plan']
    result = score.recount(start,plan,pin(plan),ev,seal)
    pairs = []
    outcomes = {k:[] for k in ('short','long')}
    for i,(reg,old,summary,session,row) in enumerate(zip(plan['jobs'],units,spec['calibration'],ev['sessions'],
                                                       result['sessions'],strict=True)):
        pair = crossing(i,reg,summary,old['motion'],session,row['transport'])
        for a in ('fixed','adaptive'):
            x = row['result'][a]
            g = x['grade']
            require(x['loaded_to_brain']==int(a=='adaptive'), 'hand-back not on load')
            pair[a+'_events'] = {k:g[k] for k in ('strict','tolerant','nominal20','peak_um','first_hold',
                   'longest_hover','first_done','high_loss_ticks','lost_after_done','other_ticks','completed')}
            outcomes[pair[a]].append(g)
        pairs.append(pair)
    measures = ('strict','tolerant','nominal20','lost_after_done')
    by_dose = {k:{a:sum(r[a] for r in v) for a in measures} for k,v in outcomes.items()}
    return dict(instrument=SPEC,plan=pin(plan),evidence=seal,starts=1,requests=4,distinct_motions=8,
                physical=16,replays=16,sim_ns_per_arm=c.N*50_000_000,by_dose=by_dose,permissions=result['card'],
                pairs=pairs,model_score=None,pace=None)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('seal',help='independently supplied canonical evidence SHA-256')
    args = ap.parse_args()
    with gzip.open(HERE/'evidence.json.gz','rb') as file:
        data = file.read()
    doc = json.loads(data)
    require(data==encode(doc), 'noncanonical input')
    result = verify(doc,args.seal)
    require(encode(result)==encode(lift.read(HERE/'summary.json')), 'summary mismatch')
    print(json.dumps(result,indent=2,allow_nan=False))
