"""Run ONLY inside the freshly generated private staging copy of the trusted package."""
from copy import deepcopy
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path.cwd()))
import menu as host
from menu import need,pin,sha,enc,wire

anchor = sys.argv[1]
cat,panel,reference = host.load(anchor)
actor = pin('non-model-dry-run')
registration,work = host.registration(panel,actor)
commitment = pin(registration)
failures = []


def rejects(label,fn,*args):
    try:
        fn(*args)
    except (ValueError,FileExistsError):
        failures.append(label)
        return
    raise ValueError('accepted invalid case: '+label)


rejects('wrong panel',host.load,pin(1))
rejects('archived actor',host.registration,panel,panel['archived_actor'])
answers = {c['header']:r for c,r in zip(panel['cases'],reference,strict=True)}
rows = [dict(key=k,turn=dict(answers[c['header']],wait_ns=10))
        for k,c in zip(registration['keys'],work,strict=True)]
ledger = dict(registration=registration,records=rows)


def score(doc):
    return host.report(anchor,doc,actor,commitment,pin(doc))


sample = host.demo(anchor)
need(enc(score(ledger)['card'])==enc(sample['card']),'interleaving changes metrics')
rejects('unsealed',host.report,anchor,ledger,actor,commitment,pin('other'))
rejects('wrong actor',host.report,anchor,ledger,pin('other'),commitment,pin(ledger))
rejects('missing',score,dict(ledger,records=rows[:-1]))
rejects('duplicate',score,dict(ledger,records=rows[:1]+rows[:-1]))
rejects('rebinding',score,dict(ledger,records=rows[::-1]))
for k,val in [('packet',pin(0)),('header',work[1]['header']),('value',True),('wait_ns',host.LIMIT),('wait_ns',False)]:
    bad = deepcopy(ledger)
    bad['records'][0]['turn'][k] = val
    rejects('drift '+k,score,bad)
bad = deepcopy(ledger)
bad['records'][0]['turn'] = answers[work[0]['header']]
rejects('archived reply reuse',score,bad)

with TemporaryDirectory() as tmp:
    d = Path(tmp)
    duplicate = d/'duplicate.json'
    duplicate.write_bytes(b'{"value":"near","value":"far"}')
    rejects('duplicate JSON',host.order.read,duplicate)
    images = (bytes(wire.SIZE),bytes([5])*wire.SIZE)
    def no_query(*args):
        raise AssertionError('unexpected dispatch')
    rejects('different images',host.run,anchor,actor,commitment,d/'wrong',lambda _:images,no_query)
    rejects('same path',host.run,anchor,actor,commitment,d/'wrong',lambda _:images,no_query)
    # Local-only synthetic namespace for exercising actual byte calls. There
    # are no private frames in the bundle. Never relax the real frame check.
    synthetic = deepcopy(panel)
    def frames(i):
        return (bytes([i+1])*wire.SIZE,bytes([i+51])*wire.SIZE)
    for case in synthetic['cases']:
        pair = frames(case['index'])
        case['images'] = list(map(sha,pair))
        case['header'] = sha(wire.header(host.cue(case),case['images']))
        case['packet'] = sha(wire.packet(host.cue(case),pair))
    old = host.load
    fake = pin(synthetic)
    fixture = [dict(r,header=c['header'],packet=c['packet'],wait_ns=host.LIMIT-1)
               for r,c in zip(reference,synthetic['cases'],strict=True)]
    def fixture_only(token):
        need(token==fake,'synthetic test only')
        return cat,synthetic,fixture
    host.load = fixture_only
    try:
        test_actor = pin('first-option-only')
        reg,_ = host.registration(synthetic,test_actor)
        calls,loads = [],[]
        def load(i):
            loads.append(i)
            return frames(i)
        def first(data,limit):
            actual,text,views = wire.receive(io.BytesIO(data))
            need(actual==data and len(views)==2 and limit==120,'bad public wire protocol')
            calls.append(sha(data))
            return text.splitlines()[2].split(' = ')[0].encode()
        dest = d/'dry'
        seal = host.run(fake,test_actor,pin(reg),dest,load,first)
        result = host.report(fake,host.order.read(dest/'ledger.json'),test_actor,pin(reg),seal)
        need(len(set(calls))==len(calls)==128 and len(set(loads))==len(loads)==32 and
             result['card']['starts']['all_first']==32 and result['card']['starts']['all_correct']==0,
             'bad synthetic scores or excessive camera use')
        rejects('bad output',host.run,fake,test_actor,pin(reg),d/'bad',load,lambda *_:b'{"first":"N/A"}')
        need(not (d/'bad'/'ledger.json').exists() and len(list((d/'bad').glob('*/spent.json')))==1,'wrong stop')
    finally:
        host.load = old
print(enc(dict(calls=len(calls),cached_pairs=32,negative_controls=len(failures),model_calls=0)).decode())
