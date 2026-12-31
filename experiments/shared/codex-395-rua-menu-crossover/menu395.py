"""Audit a fixed crossover against the archived selector. No model or renderer required to recount."""
from functools import lru_cache
from pathlib import Path
import argparse
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-393-rua-order-selector'
sys.path.insert(0,str(PREV))
import selector393 as src
from selector393 import peer, wire, need, sha, pin, enc, read, save, camera
import vla_diag_rua_menu_pairs as sdk

BASE = '3e74bb9b32282a2b28c0c256e94b406a6bd3ae61119739e3c152608c9d7be28b'


@lru_cache(maxsize=1)
def baseline():
    data = src.combined()
    need(pin(data)==BASE and enc(read(PREV/'card.json'))==enc(data),'not the closed panel')
    return data


def roster():
    rows = []
    for phase in src.PHASES:
        for r in src.roster(phase):
            q = sdk.prompt(r['index'],r['first'])
            header = sha(wire.header(q,r['images']))
            key = pin([sdk.VERSION,BASE,r['key'],header])
            rows.append(dict(r,prior=r['key'],phase=phase,original=r['header'],header=header,key=key))
    for a,b in [('prior','key'),('original','header')]:
        need(len({r[k] for r in rows for k in (a,b)})==128,'repeated input or key')
    return rows


def registration():
    baseline()
    return dict(base=BASE,selector=src.lock(),gate=src.ANCHOR,rows=roster(),version=sdk.VERSION,
                code={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in (Path(__file__),Path(sdk.__file__))})


def lock():
    p = registration()
    need(enc(read(HERE/'plan.json'))==enc(p),'registration drift')
    return pin(p)


def release():
    return dict(plan=lock(),keys=[r['key'] for r in roster()])


def approved():
    d = release()
    need(enc(read(HERE/'release.json'))==enc(d),'unapproved panel')
    return d


def recount(records):
    fixtures = read(PREV/'gate.json')
    need(peer.qualify(fixtures)==src.ANCHOR and type(records) is list and len(records)==64,'invalid roster')
    old = {r['request']:r['value'] for r in baseline()['rows']}
    new = {}
    for q,r in zip(roster(),records,strict=True):
        need(set(r)=={'key','turn'} and r['key']==q['key'],'misordered trial')
        text = sdk.prompt(q['index'],q['first'])
        new[q['request']] = peer.check_turn(r['turn'],text,q['images'],'first',fixtures)
    both = records+[r for p in src.PHASES for r in read(PREV/(p+'.json'))['records']]
    need(len({r['turn']['packet'] for r in both})==128,'duplicate packet')
    summary,rows = sdk.score({i:r['start']['gaps_um'] for i,r in enumerate(camera.panel())},old,new)
    clocks = {k:src.stats([r['turn'][k] for r in records]) for k in ('ns','wait_ns')}
    return dict(card=summary,rows=rows,records=pin(records),clocks=clocks)


def verify():
    d = read(HERE/'results.json')
    need(set(d)=={'order','records','summary'} and d['order']==pin(approved()) and
         enc(d['summary'])==enc(recount(d['records'])),'result drift')
    return d


def load(base):
    data = {}
    for p,ids in src.PHASES.items():
        directory,_ = src.folders(base,p)
        for i in ids:
            data[i] = camera.load(directory,i)
    return data


def issue(root,images,admit,exchange):
    order = approved()
    need(not root.is_relative_to(src.ROOT) and not (HERE/'results.json').exists(),'closed or unsafe')
    root.mkdir()
    save(root/'reserved.json',order)
    records = []
    fixtures = read(PREV/'gate.json')
    for q in roster():
        k = q['key']
        text = sdk.prompt(q['index'],q['first'])
        frames = images[q['index']]
        need(list(map(sha,frames))==q['images'],'wrong camera bytes')
        packet = wire.packet(text,frames)
        need(not (root/'STOP').exists() and admit(k) is True,'not admitted')
        unit = root/k
        unit.mkdir()
        save(unit/'spent.json',k)
        t = perf_counter_ns()
        response = exchange(packet,120)
        ns = perf_counter_ns()-t
        save(unit/'raw.json',response)
        row = dict(key=k,turn=peer.project(response,text,frames,'first',ns,fixtures))
        save(unit/'receipt.json',row)
        records.append(row)
    need(not (root/'STOP').exists() and order==approved(),'changed authorization')
    doc = dict(order=pin(order),records=records,summary=recount(records))
    save(root/'ledger.json',doc)
    return pin(doc)


def recheck(root,images,seal):
    order = approved()
    need(enc(read(root/'reserved.json'))==enc(order) and {p.name for p in root.iterdir()}==
         {'reserved.json','ledger.json',*order['keys']},'wrong batch')
    fixture = read(PREV/'gate.json')
    records = []
    for q in roster():
        k = q['key']
        u = root/k
        need({p.name for p in u.iterdir()}=={'raw.json','receipt.json','spent.json'} and
             read(u/'spent.json')==k,'unmatched receipt')
        text = sdk.prompt(q['index'],q['first'])
        r = read(u/'receipt.json')
        turn = peer.project(read(u/'raw.json'),text,images[q['index']],'first',r['turn']['wait_ns'],fixture)
        need(enc(r)==enc(dict(key=k,turn=turn)),'packet drift')
        records.append(r)
    doc = dict(order=pin(order),records=records,summary=recount(records))
    need(pin(doc)==seal and enc(read(root/'ledger.json'))==enc(doc),'closure mismatch')
    return doc


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    for k in ('freeze','release','verify'):
        mode.add_argument('--'+k,action='store_true')
    cli.add_argument('--private',type=Path)
    a = cli.parse_args()
    if a.private:
        print('RGB pairs',len(load(a.private.resolve())))
    if a.freeze:
        save(HERE/'plan.json',registration())
        print('plan',lock())
    elif a.release:
        save(HERE/'release.json',release())
        print('release',pin(approved()))
    else:
        doc = verify()
        x = doc['summary']
        print(pin(doc),x['card']['questions'],x['card']['starts'],x['card']['reversed_pairs'],x['clocks'])
