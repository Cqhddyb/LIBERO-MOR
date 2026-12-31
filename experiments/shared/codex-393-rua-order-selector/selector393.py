"""Registered visual order test. Host-only. Offline recount requires the standard library only."""
import argparse
from pathlib import Path
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frames393 as camera
from frames393 import ANCHOR, HERE, ROOT, PHASES, pin, enc, sha, read, save, need, peer, task
from peer393 import wire
import vla_diag_rua_order_selector as sdk


def roster(phase):
    out = []
    for i in PHASES[phase]:
        ref = camera.reference(i)
        for j in (i%2,1-i%2):
            job = task.generate(i,j)[0]
            header = sha(wire.header(sdk.prompt(i,j),ref['images']))
            key = pin([sdk.VERSION,ANCHOR,job['request'],header])
            out.append(dict(index=i,first=j,request=job['request'],images=ref['images'],header=header,key=key))
    return out


def plan():
    phases = {p:roster(p) for p in PHASES}
    for k in ('request','key','header'):
        need(len({r[k] for rows in phases.values() for r in rows})==64,'repeated '+k)
    return dict(schema=sdk.VERSION, worker=peer.lock(), gate=ANCHOR, cameras=camera.lock(), phases=phases,
                source={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in (Path(__file__),Path(sdk.__file__))})


def lock():
    p = plan()
    need(enc(p)==enc(read(HERE/'plan.json')),'plan drift')
    return pin(p)


def permit(phase):
    return dict(plan=lock(),phase=phase,frames=camera.verify(phase), keys=[r['key'] for r in roster(phase)],
                pilot=pin(verify('pilot')) if phase=='tail' else None)


def approved(phase):
    p = permit(phase)
    need(enc(p)==enc(read(HERE/(phase+'.release.json'))),'unapproved batch')
    return p


def stats(times):
    t = sorted(times)
    return dict(n=len(t),sum_ns=sum(t),p50_ns=t[(len(t)-1)//2],p95_ns=t[(95*len(t)-1)//100],max_ns=t[-1])


def recount(records,phases):
    fixtures = read(HERE/'gate.json')
    need(peer.qualify(fixtures)==ANCHOR,'unapproved endpoint')
    cases = [r for p in phases for r in roster(p)]
    need(type(records) is list and len(cases)==len(records),'wrong number of receipts')
    gaps = {}
    answers = {}
    for c,row in zip(cases,records,strict=True):
        i,j = c['index'],c['first']
        need(set(row)=={'key','turn'} and row['key']==c['key'],'wrong call order or key')
        answers[c['request']] = peer.check_turn(row['turn'],sdk.prompt(i,j),c['images'],'first',fixtures)
        gaps[i] = camera.panel()[i]['start']['gaps_um']
    need(len({r['turn']['packet'] for r in records})==len(cases),'duplicate wire call')
    card,rows = sdk.score(gaps,answers)
    clocks = {k:stats([r['turn'][k] for r in records]) for k in ('ns','wait_ns')}
    return dict(card=card,clocks=clocks,judgments=pin(rows),receipts=pin(records),physical_rollouts=0), rows


def verify(phase):
    doc = read(HERE/(phase+'.json'))
    need(set(doc)=={'release','records','summary'} and doc['release']==pin(approved(phase)) and
         enc(doc['summary'])==enc(recount(doc['records'],[phase])[0]),'changed result')
    return doc


def combined():
    docs = [verify(p) for p in PHASES]
    summary,rows = recount([r for d in docs for r in d['records']],PHASES)
    return dict(summary=summary,rows=rows,inputs=list(map(pin,docs)))


def folders(base,phase):
    pictures = camera.directory(base,phase)
    need(read(pictures/'complete.json')==camera.verify(phase) and
         enc(read(pictures/'reserved.json'))==enc(camera.permit(phase)), 'wrong camera batch')
    return pictures, base/('MOR-393-answers-'+phase+'-'+lock()[:12])


def issue(base,phase,admit,exchange):
    """Only `exchange` may talk to the stateless worker. Raw payload is prompt + ordered RGBs."""
    release = approved(phase)
    pictures,root = folders(base,phase)
    fixtures = read(HERE/'gate.json')
    need(not (HERE/(phase+'.json')).exists() and not (HERE/'tail.json').exists(),'closed')
    root.mkdir()
    save(root/'reserved.json',release)
    records = []
    for c in roster(phase):
        key = c['key']
        i = c['index']
        frames = camera.load(pictures,i)
        prompt = sdk.prompt(i,c['first'])
        packet = wire.packet(prompt,frames)
        need(not (root/'STOP').exists() and admit(key) is True,'not admitted')
        unit = root/key
        unit.mkdir()
        save(unit/'spent.json',key)
        start = perf_counter_ns()
        reply = exchange(packet,120)
        wait = perf_counter_ns()-start
        save(unit/'raw.json',reply)
        row = dict(key=key,turn=peer.project(reply,prompt,frames,'first',wait,fixtures))
        save(unit/'receipt.json',row)
        records.append(row)
    need(enc(release)==enc(approved(phase)) and not (root/'STOP').exists(),'batch drift')
    doc = dict(release=pin(release),records=records,summary=recount(records,[phase])[0])
    save(root/'ledger.json',doc)
    return pin(doc)


def recheck(base,phase,seal):
    """Independently check private replies and original bytes before publishing projections."""
    release = approved(phase)
    pictures,root = folders(base,phase)
    doc = read(root/'ledger.json')
    fixtures = read(HERE/'gate.json')
    need(pin(doc)==seal and doc['release']==pin(release) and enc(read(root/'reserved.json'))==enc(release) and
         {p.name for p in root.iterdir()}=={'ledger.json','reserved.json',*release['keys']},'unclosed roster')
    rows = []
    for c in roster(phase):
        key = c['key']
        unit = root/key
        need({p.name for p in unit.iterdir()}=={'spent.json','receipt.json','raw.json'} and
             read(unit/'spent.json')==key,'missing call')
        row = read(unit/'receipt.json')
        turn = peer.project(read(unit/'raw.json'),sdk.prompt(c['index'],c['first']),camera.load(pictures,c['index']),
                            'first',row['turn']['wait_ns'],fixtures)
        need(enc(row)==enc(dict(key=key,turn=turn)),'projection drift')
        rows.append(row)
    need(enc(doc)==enc(dict(release=pin(release),records=rows,summary=recount(rows,[phase])[0])), 'ledger drift')
    return doc


def short(summary):
    print(summary['card']['overall'],summary['card']['language_pairs'],summary['clocks'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_mutually_exclusive_group(required=True)
    for arg in ('freeze','combine','check'):
        cmd.add_argument('--'+arg,action='store_true')
    for arg in ('release','verify'):
        cmd.add_argument('--'+arg,choices=PHASES)
    a = cli.parse_args()
    if a.freeze:
        save(HERE/'plan.json',plan())
        print('plan',lock())
    elif a.release:
        need(not (HERE/(a.release+'.json')).exists(),'closed')
        order = permit(a.release)
        save(HERE/(a.release+'.release.json'),order)
        print('order',pin(order))
    elif a.verify:
        doc = verify(a.verify)
        print('ledger',pin(doc))
        short(doc['summary'])
    else:
        out = combined()
        if a.combine:
            save(HERE/'card.json',out)
        need(enc(read(HERE/'card.json'))==enc(out),'changed card')
        print('card',pin(out))
        short(out['summary'])
