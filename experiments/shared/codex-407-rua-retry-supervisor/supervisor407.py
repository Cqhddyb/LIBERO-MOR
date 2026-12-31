"""Score an entire matched panel against closed branches. No model or simulator in this CLI."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
PREV = S/'codex-406-rua-contact-retry'
MODEL = S/'codex-397-rua-menu-8b'
OTHER = S/'codex-399-rua-matched-visual-return'
sys.path[:0] = [str(PREV),str(MODEL)]
import contact406 as branch
import peer397 as peer
from contact406 import need, digest, read, save, canonical, sha, h, source
import vla_diag_rua_contact_decision as q

GATE = '8cea70d5874066fe4879831ac154d2d1bc21aad8de45e58e0e7abed48a55dca9'
PLAN406 = 'e7157472748f714017a8396938a5ba0281af7ab494c91855365f2927d5e09160'


def stats(ns):
    ticks = sorted(ns)
    n = len(ticks)
    need(n>0 and all(type(x) is int and 0<x<peer.src.LIMIT for x in ticks), 'missing or late call')
    return dict(n=n,sum_ns=sum(ticks),p50_ns=ticks[(n-1)//2],p95_ns=ticks[(95*n+99)//100-1],max_ns=ticks[-1])


def tasks(physical):
    jobs = []
    for r in physical['rows']:
        obs = r['observation']
        text = h.pairs.reference.generate(int(r['pair'].split('-')[1]),r['side'])[0]['instruction']
        for view in q.VIEWS:
            for mapping in q.MAPS:
                prompt = q.prompt(text,view,mapping,obs['dx_um'])
                header = sha(peer.wire.header(prompt,obs['images']))
                jobs.append(dict(decision=obs['packets'][1],view=view,mapping=mapping,
                                 images=obs['images'],text=prompt,header=header))
    need(len({j['header'] for j in jobs})==len(jobs),'repeated packet header')
    return sorted(jobs,key=lambda j:digest([q.VERSION,j['header']]))


def images(actor):
    """Only the two recorded worker observations at the branch, never post-decision pixels."""
    out = {}
    for phase in branch.PHASES:
        raw = gzip.decompress((PREV/(phase+'.json.gz')).read_bytes())
        doc = json.loads(raw)
        need(digest(doc)==read(PREV/(phase+'.seal.json'))['evidence'], 'changed decision records')
        for cond in branch.CONDITIONS:
            data = doc['branches'][cond+'_retry']
            for t,r in zip(data['traces'],data['ledger']['records'],strict=True):
                obs,views = branch.observation(actor,t,r['binding'])
                k = obs['packets'][1]
                need(k not in out and doc['decisions'][k]==obs, 'images or proprioception changed')
                out[k] = views
    need(len(out)==32 and {p.name for p in (actor/'observations').iterdir()}==set(out), 'unaccounted inputs')
    return out


def packet(j,frames):
    views = frames[j['decision']]
    need(j['images']==list(map(sha,views)), 'mismatched frames')
    return peer.wire.packet(j['text'],views)


def sources(archive):
    cat = h.catalog(archive)
    spec = branch.locked(cat)
    need(digest(spec)==PLAN406 and peer.gate()==GATE, 'changed physical plan or model enrollment')
    physical = branch.summarize([branch.check(cat,spec,phase) for phase in branch.PHASES])
    jobs = tasks(physical)
    need(len(jobs)==128 and len({j['decision'] for j in jobs})==32, 'wrong factorial size')
    return physical,jobs


def plan(physical,jobs,hashes):
    old = read(OTHER/'plan.json')
    need(digest(old)=='14d0b34f60319c19f43b45ed6ba25e94a15ddfbb3c5f91c336908f73cabea951','old plan drift')
    previous = sum(old['phases'].values(),[])+read(MODEL/'turns.json')
    need(len(previous)==148 and not {j['header'] for j in jobs}&{j['header'] for j in previous},'duplicate prior turn')
    actor = dict(media=peer.SNAPSHOT,protocol=peer.lock(),gate=GATE,worker='stateless',access='single-branch-choice')
    reg = []
    for j,v in zip(jobs,hashes,strict=True):
        need(h.valid(v), 'missing packet SHA-256')
        reg.append(dict(header=j['header'],packet=v,key=digest([q.VERSION,GATE,v])))
    need(len({r['key'] for r in reg})==len(set(hashes))==128 and
         not set(hashes)&{t['packet'] for t in read(MODEL/'turns.json')}, 'reused decision')
    return dict(version=q.VERSION,actor=actor,physical=digest(physical),jobs=digest(jobs),
                code={p.name:source(p) for p in (Path(__file__),Path(q.__file__),Path(branch.__file__))},
                registration=reg,limit_ns=peer.src.LIMIT)


def locked(archive,actor=None):
    physical,jobs = sources(archive)
    saved = read(HERE/'plan.json')
    if actor:
        frames = images(actor)
        hashes = [sha(packet(j,frames)) for j in jobs]
    else:
        hashes = [r['packet'] for r in saved['registration']]
    need(canonical(saved)==canonical(plan(physical,jobs,hashes)), 'changed question, actor or source')
    return saved,physical,jobs


def score(spec,physical,jobs,ledger,actor,seal):
    need(h.valid(actor) and set(ledger)=={'actor','panel','records'} and actor==ledger['actor'] and
         ledger['panel']==digest(spec) and digest(ledger)==seal, 'wrong actor, panel or seal')
    index = {s['packet']:j for s,j in zip(spec['registration'],jobs,strict=True)}
    need(len(index)==len(jobs) and type(ledger['records']) is list and len(ledger['records'])==len(index),
         'missing or repeated records')
    answers = {}
    waits = []
    for turn in ledger['records']:
        need(set(turn)=={'packet','value','wait_ns'} and turn['packet'] in index, 'unknown or duplicate answer')
        j = index.pop(turn['packet'])
        answers[j['decision'],j['view'],j['mapping']] = turn['value']
        waits.append(turn['wait_ns'])
    card = q.compare(physical['rows'],answers,branch.choose)
    return dict(actor=actor,panel=ledger['panel'],seal=seal,card=card,wait=stats(waits),
                physical_rollouts=0,online_pace=None,certified=False)


def measured(spec,physical,jobs,turns):
    fixtures = read(MODEL/'gate.json')
    records = []
    for j,k,t in zip(jobs,spec['registration'],turns,strict=True):
        v = peer.src.check_turn(t,j['text'],j['images'],'feedback',fixtures)
        need(k['packet']==t['packet'] and t['header']==j['header'], 'wrong question')
        records.append(dict(packet=k['packet'],value=v,wait_ns=t['wait_ns']))
    actor = digest(spec['actor'])
    ledger = dict(actor=actor,panel=digest(spec),records=records)
    result = score(spec,physical,jobs,ledger,actor,digest(ledger))
    result.update(generation=stats([t['ns'] for t in turns]),turns=digest(turns))
    return ledger,result


def authorize(spec,issuer):
    need(h.valid(issuer),'need an independent transport pin')
    return dict(plan=digest(spec),actor=digest(spec['actor']),issuer=issuer,gate=GATE,
                keys=digest([r['key'] for r in spec['registration']]))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',type=Path,metavar='PRIVATE_ACTOR')
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--release',metavar='ISSUER_SHA256')
    mode.add_argument('--verify',action='store_true')
    mode.add_argument('--ledger',type=Path)
    cli.add_argument('--actor')
    cli.add_argument('--seal')
    a = cli.parse_args()
    if a.freeze:
        physical,jobs = sources(a.archive)
        frames = images(a.freeze)
        spec = plan(physical,jobs,[sha(packet(j,frames)) for j in jobs])
        save(HERE/'plan.json',spec)
    else:
        spec,physical,jobs = locked(a.archive)
    if a.ledger:
        print(canonical(score(spec,physical,jobs,read(a.ledger),a.actor,a.seal)))
    elif a.verify:
        release = read(HERE/'release.json')
        need(release==authorize(spec,release['issuer']), 'release mismatch')
        ledger,result = measured(spec,physical,jobs,read(HERE/'turns.json'))
        need(canonical(ledger)==canonical(read(HERE/'ledger.json')) and
             canonical(result)==canonical(read(HERE/'summary.json')), 'summary drift')
        print(digest(result),canonical(result))
    elif a.release:
        save(HERE/'release.json',authorize(spec,a.release))
    else:
        print(digest(spec),spec['physical'],len(jobs))


if __name__=='__main__':
    main()
