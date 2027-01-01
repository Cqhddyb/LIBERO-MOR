"""Commit one visual question and its logical complement per shared pre-action state."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-458-rua-skill-veto')]
import compensate476 as bank
from compensate476 import digest, need, save, read, canonical, source, valid, card, task, sha
import audit458 as old
from audit458 import src

PLAN = 'cbce4ab05baf16f81e822e9a70e6f60256d6dcc168b600f6f1901062efabdb25'
GATE = 'f1c3c70a17b0a141987d47743ac955e3071c70da388dc42f70e64223964ebe53'
ACTOR = '9106e0b6e0c9fe5a02ecc0fd0fc644b61649f77e672cdfe50426aef19b9c652d'


def history():
    seen = old.prior.a.earlier()
    for folder, expected in [(old.prior.HERE,'922a43e494dc8bcfd484d51c582043901919656ba98cf4775cc59451740f199c'),
                             (old.tool.HERE,'dfbeea703bc63cd69efc8871fd1de82b009a52a1553c14f1cd44f69831358347'),
                             (old.HERE,'28e3b42c50e16c11067360d169e00dafe5afce1261b44bf4f6459b08007d14c8')]:
        p = read(folder/'plan.json')
        need(digest(p) == expected, 'wrong earlier actor')
        for entry in p['registration']:
            old.v.a.register(seen,entry)
    need({k:len(ids) for k,ids in seen.items()} == dict(header=728,key=728,packet=704), 'unclosed history')
    return seen


def gate():
    fixture = read(old.prior.HERE/'gate.json')
    need(digest(fixture) == GATE and fixture['snapshot'] == src.SNAPSHOT == ACTOR and
         digest(old.prior.a.small.enrollment()) == GATE, 'wrong CPU registration')
    return fixture


def ordered(plan, doc):
    """No dose, grade, timing, or evaluator fields go to the model."""
    jobs = []
    for n in range(0,len(doc['units']),2):
        e = plan['jobs'][n]
        first, other = doc['units'][n:n+2]
        bank.pair_check(first,other)
        instruction = task.generate(e['index'], e['role'])[0]['instruction']
        for positive in (True,False):
            text = card.prompt(instruction,positive)
            header = sha(src.wire.header(text,first['views']))
            jobs.append(dict(pair=n//2,positive=positive,text=text,images=first['views'],header=header))
    need(len({j['header'] for j in jobs}) == len(jobs) == 64, 'aliased visual question')
    return sorted(jobs,key=lambda j:j['header'])


def payload(job, frames):
    raw = [frames[pin] for pin in job['images']]
    need(list(map(sha,raw)) == job['images'], 'image commitment mismatch')
    return raw


def packet(job, frames):
    return src.wire.packet(job['text'],payload(job,frames))


def prepare(plan, groups, doc, frames=None):
    need(digest(plan) == PLAN and task.TICKS == 280, 'wrong intervention')
    seal = bank.support(plan,groups,doc)
    gate()
    jobs = ordered(plan,doc)
    seen = history()
    lineage = digest({k:sorted(ids) for k,ids in seen.items()})
    ref = None if frames is not None else read(HERE/'questions.json')['registration']
    reg = []
    for n,job in enumerate(jobs):
        raw = sha(packet(job,frames)) if frames is not None else ref[n]['packet']
        item = old.prior.a.manifest_item(dict(header=job['header'],packet=raw))
        need(item['key'] == digest([ACTOR,raw]), 'wrong model identity')
        old.v.a.register(seen,item)
        reg.append(item)
    cfg = dict(plan=PLAN, physical=seal, queries=digest(jobs), reader=source(Path(__file__)),
               history=lineage, actor=ACTOR, gate=GATE, registration=reg)
    return cfg, jobs


def check_answers(cfg, jobs, turns):
    proof = gate()
    result = {}
    for meta,job,t in zip(cfg['registration'],jobs,turns,strict=True):
        need(old.prior.a.manifest_item(t) == meta and job['header'] == t['header'], 'wrong packet')
        src.check_turn(t,job['text'],job['images'],'feedback',proof)
        coord = (job['pair'],job['positive'])
        need(type(t['value']) is bool and coord not in result, 'not a unique decision')
        result[coord] = t
    need(len(result) == 64, 'missing answer')
    return result
