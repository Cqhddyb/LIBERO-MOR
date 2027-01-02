"""Rebind the exact 476/481 packets to a different, previously enrolled visual supervisor.

Only packet bytes cross the model boundary. Point, age and question polarity
are organizer-side join keys. A previous call under this actor is never reused.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLDER = HERE.parent/'codex-461-rua-progress-sufficiency'
CLOCK = HERE.parent/'codex-484-rua-recovery-clock'
sys.path[:0] = [str(HERE),str(OLDER),str(CLOCK)]
import probe461 as prev
import read484 as clock
from read484 import age, canonical, digest, read, valid, need
from probe461 import peer, source, sha, save

VERSION = 'carry-supervisors-v1'
GATE = '8cea70d5874066fe4879831ac154d2d1bc21aad8de45e58e0e7abed48a55dca9'
FORECAST = '34aa6d2571aa7477c31a69aabd1bedb923e329262ffdcc842a49b510af9200fc'
OUTCOMES = 'e946439f0d3b5d8e58f238345f1d29dd6ae3d71492aff9757d429fb7a9a6f133'
ARMS = ('fresh','old')


def history():
    prior = read(OLDER/'plan.json')
    seen = prev.history()
    need(digest(prior) == FORECAST and prior['actor']['gate'] == GATE == peer.gate(), 'changed 8B record')
    for item in prior['registration']:
        prev.old.lift.register(seen,item)
    need({k:len(v) for k,v in seen.items()} == dict(header=708,packet=688,key=580), 'history incomplete')
    return seen


def coordinates(job):
    key = (job['arm'],job['pair'],job['positive'])
    need(key[0] in ARMS and type(key[1]) is int and 0 <= key[1] < 32 and type(key[2]) is bool, 'wrong point')
    return key


def payload(job, frames):
    return age.q.payload(job,frames)


def packet(job, frames):
    return peer.wire.packet(job['text'],payload(job,frames))


def bind(job, raw):
    need(job['header'] == sha(peer.wire.header(job['text'],job['images'])) and valid(raw), 'different wire')
    return dict(header=job['header'],packet=raw,key=digest([prev.live.prev.q.VERSION,GATE,raw]))


def design(frames=None):
    cfg, fresh, _, _ = age.panel.controls()
    stale, before, _, _ = age.registered()
    need(digest(read(CLOCK/'report.json')) == OUTCOMES and peer.SNAPSHOT != age.q.ACTOR, 'incorrect panel')
    need(digest(cfg)==age.FRESH and digest(stale)==age.REGISTERED, 'changed question set')
    age.check_views(before)
    seen = history()
    fingerprint = digest({k:sorted(v) for k,v in seen.items()})
    pairs = []
    for name, rows, inputs in [('fresh',fresh,cfg),('old',before,stale)]:
        for j,m in zip(rows,inputs['registration'],strict=True):
            job = dict(j,arm=name)
            entry = bind(job,m['packet'])
            need(entry['header'] == m['header'] and entry['key'] != m['key'], 'not a different supervisor')
            if frames is not None:
                need(sha(packet(job,frames)) == m['packet'], 'not the original packet')
            prev.old.lift.register(seen,entry)
            pairs.append((job,entry))
    pairs.sort(key=lambda item:digest([VERSION,item[0]['header']]))
    jobs = [j for j,_ in pairs]
    need(len(jobs)==128 and {coordinates(j) for j in jobs} ==
         {(v,i,b) for v in ARMS for i in range(32) for b in (True,False)}, 'unpaired questions')
    actor = dict(gate=GATE,media=peer.SNAPSHOT,protocol=peer.lock())
    return dict(version=VERSION,actor=actor,history=fingerprint,source=source(Path(__file__)),
                questions=[age.FRESH,age.REGISTERED],clock=OUTCOMES,jobs=digest(jobs),
                registration=[entry for _,entry in pairs]),jobs


def locked(frames=None):
    data = design(frames)
    need(canonical(read(HERE/'plan.json')) == canonical(data[0]), 'unregistered panel')
    return data


def authorize(plan,issuer):
    return prev.authorize(plan,issuer)


def verify(turn, job, meta, gate):
    need(bind(job, turn['packet']) == meta, 'wrong packet or model key')
    answer = peer.src.check_turn(turn,job['text'],job['images'],'feedback',gate)
    need(type(answer) is bool, 'not a binary answer')
    return coordinates(job)


def join(plan,jobs,turns):
    need(digest(jobs) == plan['jobs'] and plan['actor']['gate']==GATE and peer.gate()==GATE, 'wrong job list')
    need(plan['actor'] == dict(gate=GATE,media=peer.SNAPSHOT,protocol=peer.lock()), 'wrong actor')
    # Same image/prompt bytes are intentional; an archived response cannot stand in for a new call.
    previous = {digest(t) for folder in (age.q.HERE,age.HERE) for t in read(folder/'turns.json')}
    need(len(previous)==128 and previous.isdisjoint(map(digest,turns)), 'borrowed control receipt')
    gate = read(prev.MODEL/'gate.json')
    results = {kind:{} for kind in ARMS}
    for job, meta, turn in zip(jobs,plan['registration'],turns,strict=True):
        arm, i, positive = verify(turn,job,meta,gate)
        need((i,positive) not in results[arm], 'duplicate reply')
        results[arm][i,positive] = turn
    need(all(len(v)==64 for v in results.values()), 'missing questions')
    return results
