"""Rebuild the paired upper-policy comparison. No inference, simulation or network access."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
CROSS = S/'codex-444-rua-view-polarity'
sys.path[:0] = [str(HERE), str(CROSS)]
import views444 as v
import peer452 as small
from peer452 import need, enc, pin, sha, valid, read, save, src
from views444 import cross

PANEL = 'c312dd4a739f6c5ce404ea8f758ce6dda460b7e80c92c85f8cae2579488addd2'
REFERENCE = 'c1addd73b8228e6adf53f24708f0253338d60205af8a9bf2ca814c8abbb74e4c'


def earlier():
    # Include the old 2B issuer even on its original stack. A new device is not a new input.
    seen = {k:set() for k in ('key','header','packet')}
    def visit(x):
        if isinstance(x, dict):
            for k,y in x.items():
                if k in seen and valid(y):
                    seen[k].add(y)
                visit(y)
        elif isinstance(x,list):
            for y in x:
                visit(y)
    for folder in ('codex-383-rua-intent-worker','codex-385-rua-schema-constrained',
                   'codex-393-rua-order-selector','codex-394-rua-visual-return','codex-395-rua-menu-crossover'):
        visit(read(S/folder/'plan.json'))
    visit(read(src.PREV/'ledger.json'))
    for phase in ('pilot','tail'):
        visit(read(src.HERE/(phase+'.json')))
    visit(read(S/'codex-395-rua-menu-crossover'/'results.json'))
    return seen


def manifest_item(t):
    # Reuse the same media-bound identity even if the worker is ever ported again.
    return dict(header=t['header'],packet=t['packet'],key=pin([src.SNAPSHOT,t['packet']]))


def design(private=None):
    """Take all 128 headers once. Never ask the larger actor again."""
    spec, previous, extra, frames = v.locked(None if private is None else private[0])
    panel, archived = previous
    turns = read(CROSS/'turns.json')
    ledger, old = v.measured(spec,previous,extra,turns)
    need(pin(old)==REFERENCE and pin(panel)==PANEL and enc(ledger)==enc(read(CROSS/'ledger.json')),
         'unverified reference answers')
    jobs = {}
    def add(j,t):
        key = t['header']
        need(key not in jobs and key==j['header'] and key==sha(src.wire.header(j['text'],j['images'])) and
             t['value'] is ledger['answers'][key], 'ambiguous old input')
        if private is not None:
            need(sha(v.packet(j,frames))==t['packet'], 'private RGB mismatch')
        jobs[key] = (j,t)
    for phase in v.a.ORDER:
        doc = v.a.ref.ref.read(v.LIVE/(phase+'.json.gz'))
        for label,i,_ in v.a.batches(phase):
            for role,call in enumerate(doc[label]['calls']):
                t = call['turn']
                need(t['header'] in archived, 'not a live decision')
                add(dict(text=v.a.prompt(i,role),images=call['images'],header=t['header']),t)
    for j,t,ident in zip(extra,turns,spec['registration'],strict=True):
        add(j,t)
        if private is not None:
            unit = private[1]/ident['key']
            b = v.packet(j,frames)
            need((unit/'packet.bin').read_bytes()==b and read(unit/'verified.json')==t,'444 packet drift')
            r = read(unit/'raw.json')
            need(enc(src.project(r['reply'],j['text'],v.payload(j,frames),'feedback',r['wait_ns'],
                                 read(v.MODEL/'gate.json')))==enc(t), '444 reply drift')
    need(len(jobs)==128 and set(jobs)==cross.validate(panel), 'incomplete or shared input')
    seen = earlier()
    nprior = {k:len(val) for k,val in seen.items()}
    jobs = [jobs[h] for h in sorted(jobs)]
    registration = []
    for _,t in jobs:
        m = manifest_item(t)
        v.a.register(seen,m)
        registration.append(m)
    plan = dict(panel=PANEL,reference=REFERENCE,snapshot=src.SNAPSHOT,worker=pin(small.descriptor()),
                expected_gate=pin(small.enrollment()),prior_distinct=nprior,inputs=pin(jobs),
                reader=v.source(Path(__file__)),registration=registration)
    return plan, panel, jobs, frames, old['card']


def paired(a,b):
    need(len(a)==len(b)>0 and all(type(x) is bool for x in [*a,*b]),'invalid matched observations')
    return dict(n=len(a),both=sum(x and y for x,y in zip(a,b)),neither=sum(not x and not y for x,y in zip(a,b)),
                only_2b=sum(x and not y for x,y in zip(a,b)),only_8b=sum(y and not x for x,y in zip(a,b)))


def comparison(left,right):
    need(left['panel']==right['panel'], 'not matched')
    x,y = left['rows'],right['rows']
    ids = lambda rows: [(r['start'],r['role']) for r in rows]
    need(ids(x)==ids(y) and len(set(ids(x)))==len(x), 'different or reordered roles')
    def matched(fn):
        return paired(fn(x),fn(y))
    def by_field(k,kind):
        codes = [c for c in cross.CODES if c[0]==c[1] and c[0] in kind]
        return matched(lambda rows:[r[k][c] for r in rows for c in codes])
    def robust(r):
        return all(r['coherent_correct'].values())
    starts = sorted({i for i,_ in ids(x)})
    return dict(correct={k:by_field('coherent_correct',k) for k in ('H','L','HL')},
                strict_lookup=by_field('strict_lookup','HL'),
                robust_requests=matched(lambda rows:[robust(r) for r in rows]),
                robust_starts=matched(lambda rows:[all(robust(r) for r in rows if r['start']==i) for i in starts]),
                conflict_hold=matched(lambda rows:[r['semantic_hold'][c] for r in rows for c in cross.CODES if c[0]!=c[1]]))


def checked(job,old,turn,fixture):
    value = src.check_turn(turn,job['text'],job['images'],'feedback',fixture)
    need(type(value) is bool and all(turn[k]==old[k] for k in ('header','packet','length','input_tokens')),
         'not the same packet and text tokens')
    return value


def result(data,turns):
    plan,panel,jobs,_,ref = data
    fixture = read(HERE/'gate.json')
    need(small.qualify(fixture)==plan['expected_gate'] and enc(plan)==enc(read(HERE/'plan.json')), 'input drift')
    answers = {}
    for (j,t),row,index in zip(jobs,turns,plan['registration'],strict=True):
        need(manifest_item(row)==index and j['header'] not in answers, 'out of order or duplicate input')
        answers[j['header']] = checked(j,t,row,fixture)
    actor = pin([src.SNAPSHOT,plan['worker'],plan['expected_gate'],'stateless-restricted-feedback'])
    ledger = dict(actor=actor,panel=PANEL,answers=answers)
    doc = cross.external(panel,PANEL,actor,ledger,pin(ledger))
    doc.update(paired=comparison(doc['card'],ref), reference=REFERENCE, plan=pin(plan),
               generation_ns=v.a.distribution(t['ns'] for t in turns),roundtrip_ns=v.a.distribution(t['wait_ns'] for t in turns),
               turns=pin(turns),new_offline_calls=len(turns),new_live_calls=0)
    return ledger,doc


if __name__=='__main__':
    data = design()
    plan = data[0]
    need(enc(plan)==enc(read(HERE/'plan.json')), 'changed registration')
    print('plan',pin(plan),len(plan['registration']))
    if sys.argv[1:]==['--verify']:
        ledger,report = result(data,read(HERE/'turns.json'))
        need(enc(ledger)==enc(read(HERE/'ledger.json')) and enc(report)==enc(read(HERE/'report.json')), 'edited card')
        print('report',pin(report),'ledger',pin(ledger))
        print(enc(report['paired']).decode())
    else:
        need(not sys.argv[1:], 'use --verify for completed results')
