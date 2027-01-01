"""One observed wait -> an equal number of simulated hold ticks. Not an online agent run."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-413-rua-live-takeover')]
import vla_diag_pair_host as h
from vla_diag_pair_host import canonical,digest,need,read,save,sha,source,valid
import vla_diag_rua_block_wait as clocks
import live413 as live

REFERENCE = '3024c8d5e4cf6f4299d58ec66d89147d0dfb2fd748ec803ac084f029361ac4cf'
VERSION = 'one-delayed-feedback-fixed-tail-v1'
MODES = ('exchange','worker')
STEP = 50_000_000
PLAN = HERE/'plan.json'


def offset(ns):
    need(type(ns) is int and ns>0,'invalid waiting time')
    return min(120,(ns+STEP-1)//STEP)


def shift(tape,delay):
    need(type(delay) is int and 1<=delay<=120 and len(tape)==280*28,'bad hold or tape')
    head = tape[:160*28]
    hold = b'\0'*24+head[-4:]
    out = head+hold*delay+tape[160*28:(280-delay)*28]
    # Independent row-wise check, including signed zero and exact finger bytes.
    vectors = list(struct.iter_unpack('<7f',tape))
    need(all(-1<=v<=1 for x in vectors for v in x),'out of range source')
    rebuilt = [vectors[j] if j<160 else (0.,)*6+(vectors[159][6],) if j<160+delay else vectors[j-delay]
               for j in range(280)]
    need(b''.join(struct.pack('<7f',*x) for x in rebuilt)==out and out!=tape,'unchanged or altered control')
    return out


def sources(archive):
    data = live.locked(archive)
    cat,spec = data[:2]
    starts = {s['id']:s for s in cat['starts']}
    card = read(HERE.parent/'codex-424-rua-block-wait/card.json')
    need(digest(card)==REFERENCE and card['sources']['413']==clocks.rua.LIVE_REPORT,'wrong block report')
    index = {(k,r['request']):r for k in live.SKILLS for r in card['panels'][k]['rows']}
    rows,lookup = [],{}
    for phase,seal in zip(clocks.PHASES,clocks.LIVE_SEALS,strict=True):
        old = live.check(data,phase)['rows']
        doc = clocks.original(live.HERE,phase,seal)
        rows.extend(old)
        for cond in live.ORDER[phase]:
            ev = doc[cond]['evidence']
            jobs = spec['batches'][phase][cond]['plan']['registration']['jobs']
            for j,r,tr in zip(jobs,ev['ledger']['records'],ev['traces'],strict=True):
                row, = [x for x in old if (x['condition'],x['pair'],x['side'])==(cond,j['pair'],j['side'])]
                ref = index[cond,j['request']]
                b = tr['blocks'][8]
                waits = dict(exchange=row['model_wait_ns'],worker=b['upper_ns']+b['skill_ns'])
                need(ref['strict']==row['strict'] and waits['exchange']==ref['model']['inside_upper_ns'] and
                     b['at']==160 and ref['peak_block']==9 and waits['worker']==ref['peak_wait_ns'] and
                     0<waits['exchange']<waits['worker'] and j['key'] not in lookup and
                     row['takeover']==(cond=='stall') and starts[j['pair']]['code']=='400','unbound decision')
                lookup[j['key']] = dict(phase=phase,condition=cond,job=j,record=r,trace=tr,waits=waits,
                                         start=starts[j['pair']],original=row['strict'],rescue=row['rescue'])
    need(digest(live.summarize(rows))==clocks.rua.LIVE_REPORT and len(lookup)==len(index)==32,'source mismatch')
    return lookup


def tape(store,ref):
    j = ref['job']
    loc = store/j['key']
    data = (loc/'applied.bin').read_bytes()
    t = ref['trace']
    need(read(loc/'issued.spent')==j['key'] and read(loc/'trace.json')==t and
         read(loc/'measured.json')['record']==ref['record'] and sha(data)==t['commands'] and
         read(loc/'replay.spent')==dict(commands=t['commands'],motion=t['replayed']) and
         sha((loc/'input.bddl').read_bytes())==j['bddl'] and
         [sha(data[i:i+560]) for i in range(0,len(data),560)]==[b['applied'] for b in t['blocks']],
         'not the verified original command stream')
    return data


def bind(ref,mode,commands):
    j = ref['job']
    ns = ref['waits'][mode]
    need(valid(commands) and commands!=ref['trace']['commands'],'missing or unchanged commands')
    key = digest([VERSION,j['request'],j['seed'],j['screen'],commands])
    return dict(key=key,source=j['key'],condition=ref['condition'],wait=mode,ns=ns,ticks=offset(ns),
                request=j['request'],pair=j['pair'],side=j['side'],commands=commands,original=ref['trace']['commands'])


def design(lookup,hashes):
    book = {k:[] for k in clocks.PHASES}
    for key,ref in lookup.items():
        for mode in MODES:
            book[ref['phase']].append(bind(ref,mode,hashes[key,mode]))
    jobs = sum(book.values(),[])
    need([len(p) for p in book.values()]==[16,48] and len({j['key'] for j in jobs})==64 and
         len({(j['request'],j['commands']) for j in jobs})==64 and
         all(j['key'] not in lookup for j in jobs),'duplicate or wrong size')
    return dict(version=VERSION,reader=source(Path(__file__)),clock_source=source(Path(clocks.__file__)),
                reference=REFERENCE,original=clocks.rua.LIVE_REPORT,host=h.host_pin(),phases=book)


def private(lookup,store):
    hashes = {}
    for key,ref in lookup.items():
        raw = tape(store,ref)
        for mode in MODES:
            hashes[key,mode] = sha(shift(raw,offset(ref['waits'][mode])))
    return design(lookup,hashes)


def opened(lookup):
    plan = read(PLAN)
    hashes = {(j['source'],j['wait']):j['commands'] for part in plan['phases'].values() for j in part}
    need(canonical(plan)==canonical(design(lookup,hashes)),'changed assignment')
    return plan


def fresh(store,lookup,jobs):
    need(store.is_dir() and not store.resolve().is_relative_to(h.ROOT) and not (store/'STOP').exists() and
         all(not (store/j['key']).exists() for j in jobs),'spent or stopped')
    targets = {(lookup[j['source']]['job']['bddl'],j['commands']) for j in jobs}
    need(len(targets)==len(jobs),'duplicate material')
    bddls = {x for x,_ in targets}
    for folder in store.iterdir():
        if not (valid(folder.name) and (folder/'input.bddl').is_file()):
            continue
        sig = sha((folder/'input.bddl').read_bytes())
        if sig in bddls and (folder/'applied.bin').is_file():
            need((sig,sha((folder/'applied.bin').read_bytes())) not in targets,'existing commands at this start')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('--freeze',type=Path,metavar='PRIVATE')
    args = parser.parse_args()
    refs = sources(args.archive)
    if args.freeze:
        plan = private(refs,args.freeze)
        fresh(args.freeze,refs,sum(plan['phases'].values(),[]))
        save(PLAN,plan)
    plan = opened(refs)
    print('single-decision physical delay',digest(plan))
    for k in MODES:
        for cond in live.SKILLS:
            d = [offset(r['waits'][k]) for r in refs.values() if r['condition']==cond]
            print(k,cond,len(d),min(d),max(d),d.count(120))
