"""Verify the 8B external submission against the two committed menus without a GPU."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
KIT = HERE.parent/'codex-396-rua-menu-kit'
sys.path[:0] = [str(HERE),str(KIT)]
import peer397 as peer
from peer397 import pin,need,enc,sha,read,save,wire
import bundle396 as kit
from bundle396 import src

GATE = '8cea70d5874066fe4879831ac154d2d1bc21aad8de45e58e0e7abed48a55dca9'
ARCHIVE = '6b44c11a8e07085ae0b4acef7f394886314706f31a9f2e421c06586504f70df8'
PANEL = '61ae3f9dc97613da95a8a556757506f22aa8e75d5ecd0e3daf18c2d6761aafa4'
VERSION = 'paired-menu-host-v1'


@lru_cache(maxsize=1)
def inputs():
    panel,example,prior = kit.sources()
    need(kit.read(KIT/'archive.json')['archive_sha256']==ARCHIVE and pin(panel)==PANEL and
         len(panel['cases'])==len(example)==128 and panel['version']==VERSION,'wrong kit')
    cases = sorted(panel['cases'],key=lambda c:pin([VERSION,c['header']]))
    return cases,{r['packet']:r for r in example},prior


def prompt(c):
    return (kit.m.sdk if c['reverse'] else src.sdk).prompt(c['index'],c['first'])


def plan():
    cases,previous,_ = inputs()
    need(peer.gate()==GATE and len(previous)==128,'unverified input')
    declaration = dict(model='Qwen/Qwen3-VL-8B-Instruct',media=peer.SNAPSHOT,protocol=peer.lock(),
                       gate=GATE,host=ARCHIVE,stateless=True,processor='cpu',threads=8,scope='tool-selection-only',
                       code={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n'))
                             for p in (Path(__file__),HERE/'adapter397.py')})
    actor = pin(declaration)
    keys = [pin([actor,VERSION,c['packet']]) for c in cases]
    older = {r[k] for r in kit.m.roster() for k in ('prior','key')}
    need(len(set(keys))==128 and not older.intersection(keys) and
         all(c['header']==sha(wire.header(prompt(c),c['images'])) for c in cases),'key collision or prompt drift')
    registration = dict(version=VERSION,panel=PANEL,actor=actor,keys=keys)
    return dict(declaration=declaration,registration=registration,commitment=pin(registration),inputs=pin(cases))


def lock():
    d = plan()
    need(enc(read(HERE/'plan.json'))==enc(d),'registration drift')
    return pin(d)


def paired_bool(old,new):
    need(set(old)==set(new),'different question sets')
    counts = Counter(('both' if new[k] else 'only_2b') if old[k] else
                     ('only_8b' if new[k] else 'neither') for k in old)
    return dict(n=len(old),**{k:counts[k] for k in ('both','only_2b','only_8b','neither')})


def compare(old,new):
    def questions(rows):
        return {r['request']:r['accuracy']=='both' for r in rows}
    def starts(rows):
        return {i:all(r['accuracy']=='both' for r in rows if r['index']==i) for i in range(32)}
    def flips(rows):
        return {r['request']:r['original']!=r['reversed'] for r in rows}
    def stable(rows):
        return {r['request']:r['behavior']=='first_both' for r in rows}
    need(len(old)==len(new)==64 and all(len(questions(rows))==64 and
         Counter(r['index'] for r in rows)==Counter({i:2 for i in range(32)}) for rows in (old,new)),
         'incomplete panel')
    return {k:paired_bool(fn(old),fn(new)) for k,fn in [('robust_questions',questions),('complete_starts',starts),
                                                       ('flipped',flips),('first_twice',stable)]}


def recount(ledger,evidence,seal):
    expected = plan()['registration']
    need(set(ledger)=={'registration','records'} and enc(ledger['registration'])==enc(expected) and
         pin(ledger)==seal and type(ledger['records']) is list and type(evidence) is list and
         len(ledger['records'])==len(evidence)==128,'bad closure')
    cases,example,prior = inputs()
    answers = [{},{}]
    fixtures = read(HERE/'gate.json')
    waits = []
    for r,t,c,k in zip(ledger['records'],evidence,cases,expected['keys'],strict=True):
        value = peer.src.check_turn(t,prompt(c),c['images'],'first',fixtures)
        wait = r['turn']['wait_ns']
        projected = dict(header=c['header'],packet=c['packet'],value=value,wait_ns=wait)
        need(enc(r)==enc(dict(key=k,turn=projected)) and t['packet']==c['packet'] and
             type(wait) is int and t['wait_ns']<=wait<peer.src.LIMIT and
             enc(projected)!=enc(example[c['packet']]),'wrong identity, envelope or borrowed receipt')
        answers[int(c['reverse'])][c['request']] = value
        waits.append(wait)
    gaps = {i:r['start']['gaps_um'] for i,r in enumerate(src.camera.panel())}
    card,rows = kit.m.sdk.score(gaps,*answers)
    return dict(seal=seal,actor=expected['actor'],evidence=pin(evidence),card=card,decisions=pin(rows),
                comparison=compare(prior['rows'],rows),adapter=src.stats(waits),
                exchange=src.stats([t['wait_ns'] for t in evidence]),generation=src.stats([t['ns'] for t in evidence]),
                physical_rollouts=0)


def verify():
    lock()
    doc = read(HERE/'summary.json')
    ledger = read(HERE/'ledger.json')
    evidence = read(HERE/'turns.json')
    need(enc(recount(ledger,evidence,doc['seal']))==enc(doc),'summary drift')
    return doc


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_mutually_exclusive_group(required=True)
    cmd.add_argument('--freeze',action='store_true')
    cmd.add_argument('--verify',action='store_true')
    a = cli.parse_args()
    if a.freeze:
        p = plan()
        save(HERE/'plan.json',p)
        print('plan',lock(),'actor',p['registration']['actor'],'commitment',p['commitment'])
    else:
        result = verify()
        print('summary',pin(result),result['card']['questions'],result['card']['starts'],result['comparison'])
