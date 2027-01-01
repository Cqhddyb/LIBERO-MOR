"""Freeze loaded decision pairs by actual start and complete command identity, not by arm label."""
from pathlib import Path
import os
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
S = HERE.parent
VIS = S/'codex-443-rua-visual-release'
OLD = S/'codex-470-rua-block-time-fidelity'
sys.path[:0] = [str(ROOT/'scripts'), str(VIS), str(S/'codex-471-rua-lift-progress')]
import audit471 as prior
import release443 as v
import vla_diag_rua_release_deadline as clock
import vla_diag_rua_lift_progress as progress
from release443 import host, sha, need, source, digest, read, save, canonical

VERSION = 'lift-release-deadline-1'
MODES = ('quarter','full')


def dependencies():
    paths = [Path(__file__), Path(prior.__file__), Path(v.__file__), Path(progress.__file__),
             Path(clock.__file__), OLD/'run470.py', S/'codex-457-rua-gripper-semantics'/'run457.py',
             S/'codex-457-rua-gripper-semantics'/'grip457.py', S/'codex-446-atlas-native-lift'/'suffix446.py',
             Path(host.__file__), ROOT/'scripts/vla_diag_rua_lift_runtime.py']
    return {f.resolve().relative_to(ROOT).as_posix(): source(f) for f in paths}


def originals():
    data = v.design()
    starts = {s['index']:s for s in data[0]['starts']}
    spec = data[1]
    need(digest(spec)==prior.PIN, 'different 443 plan')
    rows, cells = [], []
    for phase in v.ORDER:
        doc = host.ref.ref.read(VIS/(phase+'.json.gz'))
        need(digest(doc)==prior.EVIDENCE[phase], 'different 443 batches')
        rows.extend(v.check(data, phase)['rows'])
        for label, i, end in v.batches(phase):
            for j in range(4):
                base = rows[len(cells)]
                need((i,j,end)==(base['start'],base['role'],base['end']), 'wrong row order')
                batch = spec['batches'][label]
                units = [doc[label][k]['units'][j] for k in v.MODES]
                jobs = [batch['plans'][k]['jobs'][j] for k in v.MODES]
                scene = starts[i]
                need(jobs[0]['request']==jobs[1]['request'] and base['model_ns']<=base['roundtrip_ns']
                     <base['callback_ns'] and units[0]['blocks'][:end//10]==units[1]['blocks'][:end//10],
                     'wrong treatment pair')
                cells.append((base,scene,jobs,units))
    report = v.summarize(v.INDEX, rows)
    need(len(cells)==32 and digest(report)==prior.REPORT==digest(read(VIS/'report.json')), 'reference mismatch')
    return cells


def physical_key(start, commands):
    need(v.valid(start) and v.valid(commands), 'malformed identity')
    return digest([start,commands])


def private_pair(store, cell, rt):
    base, scene, jobs, units = cell
    tapes = []
    for job,u in zip(jobs,units,strict=True):
        f = store/job['key']
        need(f.resolve(strict=True)==f and not (f/'STOP').exists(), 'invalid source directory')
        tape = (f/'applied.bin').read_bytes()
        raw = {k:w for k,w in u.items() if k!='attested'}
        raw['trace'] = {k:w for k,w in u['trace'].items() if k not in ('replayed','replay_ns')}
        need(read(f/'issued.spent')==job['key'] and read(f/'verified.json')==u and read(f/'measured.json')==raw
             and read(f/'replay.spent')==rt.replay_token(scene,u) and sha((f/'input.bddl').read_bytes())==job['bddl']
             and len(tape)==7840 and sha(tape)==u['trace']['commands'] and
             [sha(tape[k:k+280]) for k in range(0,7840,280)]==[b['applied'] for b in u['blocks']],
             'private execution drift')
        tapes.append(tape)
    end = base['end']
    need(all(a==b for a,b in zip(tapes[0][:end*28],tapes[1][:end*28],strict=True)) and
         all(tapes[0][t:t+24]==tapes[1][t:t+24] for t in range(0,7840,28)) and
         all(tapes[0][t+24:t+28]!=tapes[1][t+24:t+28] for t in range(end*28,(end+40)*28,28)) and
         tapes[0][(end+40)*28:]==tapes[1][(end+40)*28:], 'unexpected paired effect')
    return tapes


def build(store, *, check_history=True):
    sys.path.insert(0,str(OLD))
    import run470 as run
    need(store.resolve(strict=True)==store and store.is_dir() and not store.is_relative_to(ROOT)
         and not os.path.lexists(store/'STOP'), 'bad permanent store')
    cells = originals()
    stack = run.g.stack()
    need(stack==read(OLD/'plan.json')['stack'], 'changed physics')
    entries, tapes, records = [], {}, []
    for n,cell in enumerate(cells):
        base,s,jobs,units = cell
        x = private_pair(store,cell,run.rt)
        end,ns = base['end'],base['roundtrip_ns']
        start = digest(s['screen']['start'])
        for mode in MODES:
            pair = clock.pair(*x,end,ns,mode)
            keys = []
            for arm, tape in enumerate(x):
                y = clock.apply(tape,end,ns,mode)
                commands = sha(y)
                k = physical_key(start,commands)
                need(commands==pair['delivered'][arm] and k==run.g.key(start,commands), 'identity drift')
                keys.append(k)
                if k not in tapes:
                    entries.append(dict(cell=n, arm=arm, start=start, key=k, change=dict(commands=commands),
                                        blocks=digest([sha(y[t:t+280]) for t in range(0,7840,280)])))
                    tapes[k] = y
                else:
                    need(arm==1 and keys[0]==k and pair['remaining']==0 and tapes[k]==y,
                         'unexpected alias across treatments')
            records.append(dict(cell=n, schedule=pair, keys=keys))
    if check_history:
        # Also reject an old tape irrespective of the name of its old experiment or role.
        pending = {sha(y) for y in tapes.values()}
        for name in ('applied.bin','sent.bin'):
            for f in store.glob('*/'+name):
                need(f.resolve(strict=True)==f and f.is_file() and
                     (f.stat().st_size!=7840 or sha(f.read_bytes()) not in pending), 'historical tape collision')
    plan = dict(version=VERSION,reference=prior.REPORT,host=host.host_pin(),stack=stack,sources=dependencies(),
                steps=280,hz=20,wall_ns=v.task.WALL_NS,entries=entries,records=records,unique_treatments=list(tapes))
    verify(plan,cells)
    return plan,tapes,cells


def verify(plan,cells):
    need(len(cells)==32 and plan['version']==VERSION and plan['reference']==prior.REPORT and
         plan['host']==host.host_pin() and plan['sources']==dependencies() and
         (plan['steps'],plan['hz'],plan['wall_ns'])==(280,20,v.task.WALL_NS) and len(plan['records'])==64,
         'protocol change')
    selected = []
    for q,rec in enumerate(plan['records']):
        i,j = divmod(q,2)
        row,scene,_,units = cells[i]
        s = rec['schedule']
        mode,end,ns = MODES[j],row['end'],row['roundtrip_ns']
        # Alternative rational ceiling: ceil(ceil(ns/50ms)/d) == ceil(ns/(50ms*d)).
        d = 4 if mode=='quarter' else 1
        required = ((ns-1)//50_000_000)//d+1
        charged = min(280-end,required)
        first = end+charged+1 if end+charged<280 else None
        need(rec['cell']==i and len(s['delivered'])==2 and s==dict(mode=mode,handoff=end,roundtrip_ns=ns,
             required=required,charged=charged,remaining=280-end-charged,first_response=first,ticks=280,
             preview=True,first_original_difference=end+1,first_difference=first,distinct_tapes=1+int(first is not None),
             source=[u['trace']['commands'] for u in units],delivered=s['delivered']), 'incorrect deadline')
        start = digest(scene['screen']['start'])
        need(rec['keys']==[physical_key(start,k) for k in s['delivered']] and
             len(set(rec['keys']))==s['distinct_tapes'], 'branch mismatch')
        for arm,k in enumerate(rec['keys']):
            if arm and first is None:
                continue
            entry = plan['entries'][len(selected)]
            need(entry==dict(cell=i,arm=arm,start=start,key=k,change=dict(commands=s['delivered'][arm]),
                             blocks=entry['blocks']) and v.valid(entry['blocks']), 'wrong physical owner')
            selected.append(k)
    need(selected==plan['unique_treatments'] and len(set(selected))==len(selected)==len(plan['entries']),
         'unapproved alias')
