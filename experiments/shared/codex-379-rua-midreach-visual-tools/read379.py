"""Independently check a two-turn controller against every ordered physical branch."""
import argparse
from functools import lru_cache
from itertools import permutations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REF = HERE.parent/'codex-378-rua-midreach-relocation'
sys.path[:0] = [str(HERE),str(REF),str(ROOT/'scripts')]
from enroll379 import wire, code, enroll, generation, valid, sha, enc, need
import read378 as ref
from read378 import task, pin, read, save, LIMIT, N
import vla_diag_rua_midreach_card as card

GATE = 'd7e47d5c0ef7cb36371e96a5f0b5536513d1c76b00753824328f8cc7886bc601'
VERSION = 'midreach-generative-tools-v1'
PHASES = tuple(ref.PHASES)
TIMES = [task.BEFORE, task.RETURN, N]


@lru_cache(None)
def controls():
    stats = ref.collect()
    need(stats['gate'] and not stats['crossed'], 'ineligible controls')
    cases = {}
    for phase in PHASES:
        for doc in ref.verify(phase)['records']:
            i = doc['index']
            if not doc['arms']:
                continue
            arms = ref.group(i)['arms']
            for a,r in zip(arms,doc['arms'],strict=True):
                if a['tool']=='idle':
                    continue
                q = i,a['role'],a['event']
                cases.setdefault(q,dict(start=doc['screens'][0]['start']))[a['tool']] = r
    need(len(cases)==stats['cases'] and all(set(c)=={'start','keep','redirect'} for c in cases.values()),
         'missing tool branches')
    return cases


def ordered(phase):
    variants = list(permutations(task.EVENTS))
    return [(i,j,e) for i in ref.PHASES[phase] for j in (0,1)
            for e in variants[(2*task.INDICES.index(i)+j)%6] if (i,j,e) in controls()]


def cue(q,tool=None):
    i,j,_ = q
    text = task.generate(i,j)[0]['instruction']
    if tool is not None:
        return wire.report(text,tool)
    return wire.route(text,bool(task.INDICES.index(i)%2 ^ j))


def key(q):
    return pin([VERSION,GATE,task.generate(*q[:2])[0]['request'],q[2],sha(cue(q).encode())])


def call_key(k,field):
    return pin([k,field])


def plan():
    need(enroll(read(HERE/'gate.json'))==GATE,'unqualified endpoint')
    phases = {p:[dict(case=list(q),key=key(q),inputs=controls()[q]['keep']['images'],
                      calls=[call_key(key(q),t) for t in ('tool','aligned')],
                      prompts=[sha(cue(q,name).encode()) for name in (None,*task.TOOLS)]) for q in ordered(p)]
              for p in PHASES}
    all_rows = [r for rows in phases.values() for r in rows]
    tickets = [k for r in all_rows for k in [r['key'],*r['calls']]]
    need(len(set(tickets))==len(controls())*3==len(tickets) and all(phases.values()) and
         not set(tickets).intersection(a['key'] for i in task.INDICES for a in ref.group(i)['arms']) and
         len({pin([r['prompts'][0],r['inputs']]) for r in all_rows})==len(all_rows), 'duplicate or missing job')
    files = (Path(__file__),HERE/'run379.py',HERE/'enroll379.py',Path(card.__file__))
    return dict(version=VERSION,gate=GATE,code=code(),phases=phases,controls=[pin(ref.verify(p)) for p in PHASES],
                profile=ref.lock(),times=TIMES,hz=20,limit_ns=LIMIT,cap=wire.CAP,
                sources={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files})


def lock():
    p = plan()
    need(enc(p)==enc(read(HERE/'plan.json')),'plan drift')
    return pin(p)


def projection(reply,prompt,frames,field,wait_ns):
    """Host-side raw-byte check. Keep decoded text, images and token IDs private."""
    raw = dict(reply)
    packet = wire.packet(prompt,frames)
    images = [sha(data) for data in frames]
    need(raw.pop('packet')==sha(packet),'worker received other bytes')
    ns = raw.pop('ns')
    value = generation(raw,prompt,images,field)
    out = dict(packet=sha(packet),header=sha(wire.header(prompt,images)),input_tokens=raw['input_tokens'],
               output_tokens=pin(raw['generated']),response=sha(raw['text'].encode()),length=raw['length'],
               generated=len(raw['generated']),value=value,ns=ns,wait_ns=wait_ns)
    check_turn(out,prompt,images,field)
    return out


def check_turn(turn,prompt,images,field):
    digests = ('packet','header','input_tokens','output_tokens','response')
    need(set(turn)=={*digests,'length','generated','value','ns','wait_ns'} and
         all(valid(turn[k]) for k in digests) and turn['header']==sha(wire.header(prompt,images)) and
         all(type(turn[k]) is int for k in ('ns','wait_ns','length','generated')) and
         0<turn['ns']<=turn['wait_ns']<LIMIT and 0<turn['length']<4096 and 0<turn['generated']<=wire.CAP,
         'wrong generation, frame header or time charge')
    v = turn['value']
    need(v is None or (v in task.TOOLS if field=='tool' else type(v) is bool),'not a parsed response')
    return v


def check(row,q):
    i,j,event = q
    c = controls()[q]
    k = key(q)
    need(set(row)=={'key','images','ticks','read_ns','tool','aligned','motion','trace','wall_ns','rest_ns',
                    'replayed','replay_ns','written'} and row['key']==k and enc(row['ticks'])==enc(TIMES),
         'wrong episode, ticks or fields')
    images = row['images']
    need(type(images) is list and len(images)==3 and all(valid(v) for v in images) and
         images[:2]==c['keep']['images'] and images[2] not in images[:2], 'missing or changed view')
    value = check_turn(row['tool'],cue(q),images[:2],'tool')
    tool = value or 'keep'
    claim = check_turn(row['aligned'],cue(q,tool),images,'aligned')
    refrow = c[tool]
    m,tr = row['motion'],row['trace']
    need(enc(m)==enc(dict(refrow['motion'],key=k)) and enc(tr)==enc(refrow['trace']) and
         row['written']==m['commands'] and row['replayed']==pin([m,tr]), 'incorrect applied branch or replay')
    reads = row['read_ns']
    need(type(reads) is list and len(reads)==3 and all(type(v) is int and 0<v<LIMIT
         for v in [*reads,row['wall_ns'],row['rest_ns'],row['replay_ns']]) and
         row['wall_ns']==row['rest_ns']+sum(reads)+row['tool']['wait_ns']+row['aligned']['wait_ns'],
         'capture, deadline or charge drift')
    def score(t):
        return task.judge(c[t]['motion']['signals'],i,event,c['start']['gap_um'])[j]
    a,b = [score(t) for t in task.TOOLS]
    own = task.judge(m['signals'],i,event,c['start']['gap_um'])[j]
    return dict(index=i,role=j,event=event,condition=task.condition(event,j),tool=value,claim=claim,
                keep=a['strict'],redirect=b['strict'],physical=own['strict'],low=own['low_impact'],
                aligned=abs(own['final_gap_um'])<=20000,sustained=own['relation20'],gap_um=own['final_gap_um'],
                first_target=own['first_target'],first_other=own['first_other'],lost=own['lost_at_end'])


def summarize(records,roster):
    need(type(records) is list and len(records)==len(roster) and len(set(roster))==len(roster), 'partial cohort')
    facts = [check(r,q) for r,q in zip(records,roster,strict=True)]
    need(len({r[t]['packet'] for r in records for t in ('tool','aligned')})==2*len(records), 'duplicated call')
    ns = dict(wall=sum(r['wall_ns'] for r in records),reads=sum(sum(r['read_ns']) for r in records),
              tool=sum(r['tool']['wait_ns'] for r in records),report=sum(r['aligned']['wait_ns'] for r in records),
              rest=sum(r['rest_ns'] for r in records),replay=sum(r['replay_ns'] for r in records),
              sim=sum(r['motion']['sim_us']*1000 for r in records),
              worker=sum(r[t]['ns'] for r in records for t in ('tool','aligned')))
    result = card.report(facts)
    result.update(ns=ns,records=pin(records),calls=2*len(facts),reads=3*len(facts))
    return result,card.pair(facts)


def verify(phase):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc)=={'records','summary','plan','phase'} and doc['plan']==lock() and doc['phase']==phase and
         enc(doc['summary'])==enc(summarize(doc['records'],ordered(phase))[0]),'incorrect aggregate')
    return doc


def permit(phase):
    need(phase in PHASES,'unknown phase')
    return dict(phase=phase,plan=lock(),gate=GATE,keys=[key(q) for q in ordered(phase)],
                pilot=pin(verify('pilot')) if phase=='tail' else None)


def collect():
    return summarize([r for p in PHASES for r in verify(p)['records']], [q for p in PHASES for q in ordered(p)])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--verify',choices=PHASES)
    mode.add_argument('--release',choices=PHASES)
    mode.add_argument('--collect',action='store_true')
    opt = cli.parse_args()
    if opt.release:
        need(not (HERE/(opt.release+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(),'closed')
        order = permit(opt.release)
        save(HERE/'release.json',order)
        print(pin(order),len(order['keys']))
    elif opt.verify:
        doc = verify(opt.verify)
        print(pin(doc),doc['summary'])
    elif opt.collect:
        result,_ = collect()
        print(pin(result),result)
    else:
        if opt.freeze:
            save(HERE/'plan.json',plan())
        print('plan',lock())
