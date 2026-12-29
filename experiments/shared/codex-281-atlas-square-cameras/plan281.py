"""Bind every square request to its neutral handover, prior witness and measured coverage."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-270-atlas-destination-square')]
import run270 as source
from run270 import cpu,need,square,encode,sha,read

MANIFEST = '3d8068232d615e36648b14184a6123173b0fe4217d7232229b933d290410a281'
COVER = '1d8c5a3d15a578df16fdc07c9ee7b882a0be391242910be421b4d677cd33ca9c'
PROFILE = 'square-mesa-visual-v1'
GOALS = ('ap-bp','ap-br','ar-bp','ar-br')
ROOMS = ('main','kitchen','living','study')


def generate(ledger):
    # Build-time only. No need to deploy the broader policy ledger.
    import card270 as parent
    import coverage270 as coverage
    card = parent.build(True)
    data = json.loads(ledger.read_bytes())
    coverage_doc = coverage.census(data)
    need(encode(coverage_doc)==encode(read(parent.HERE/'coverage.json')) and
         card==read(parent.HERE/'card.json'),'prior evidence mismatch')
    measured = {r['semantic_id'] for r in data if r['complete']}
    with TemporaryDirectory() as d:
        kit = Path(d)/'kit'
        need(parent.export(card,kit)==MANIFEST,'different request file')
        doc = read(kit/'manifest.json')
    novel = sorted({e['semantic'] for e in doc['entries']}-measured)
    return dict(profile=PROFILE,manifest=doc,unmeasured=novel,physical=source.source.PARENT,
                resolution=256,neutral=30,hz=20,repeat=2,threshold=86,samples=0)


def load():
    raw = gzip.decompress((HERE/'plan.json.gz').read_bytes())
    data = json.loads(raw)
    need(encode(data)+b'\n'==raw and sha(encode(data['manifest']))==MANIFEST and
         sha(encode(data['unmeasured']))==COVER,'plan input changed')
    return data,sha(encode(data))


@lru_cache(None)
def verified():
    doc,stamp = load()
    entries = doc['manifest']['entries']
    need(doc['profile']==PROFILE and doc['physical']==source.source.PARENT and len(entries)==604 and
         len(set(e['request'] for e in entries))==604 and len({e['semantic'] for e in entries})==172 and
         len(doc['unmeasured'])==38 and tuple(square.GOALS)==GOALS,'invalid request set')
    source_rows = source.source.physical()['rows']
    slots = [e['slot'] for e in entries[::4]]
    need(slots==sorted(set(slots)) and len(slots)==151,'duplicate start')
    lead,jobs = {},{}
    for i,slot in enumerate(slots):
        scene = square.SCENES[cpu.scene(slot).id]
        a,b = source_rows[slot]['branches']
        need(encode(a)==encode(b) and not cpu.check(scene,a),'bad parent')
        lead.setdefault(scene.arena,slot)
        group = []
        for e,g in zip(entries[4*i:4*i+4],GOALS,strict=True):
            m,text = scene.compile(0,g)
            need(e['slot']==slot and e['goal']==g and e['start']==m['start_id'] and e['request']==m['request_id']
                 and e['bddl']==sha(text.encode()) and e['metadata']==sha(encode(m)) and
                 e['semantic']==m['semantic_id'] and e['reset']==sha(encode(a)),'wrong input')
            job = dict(e,scene=scene.id,room=scene.arena,seed=m['seed'],trace=a['state']['trace'],end=a['state']['end'])
            job['key'] = sha(encode([stamp,PROFILE,job]))
            group.append(job)
        jobs[slot] = group
    need(set(lead)==set(ROOMS),'missing room')
    return jobs,sorted(lead.values()),stamp


def high_assets():
    ref = HERE.parent/'codex-110-atlas-four-workspaces/assets.json'
    inventory = read(ref)
    base = (HERE.parents[2]/'libero/libero/assets').resolve(strict=True)
    need(sha(encode(inventory)+b'\n')==source.p.old.ASSETS and len(inventory)==124,'changed high-table inventory')
    for key,pin in inventory.items():
        p = base/key
        need(p.resolve(strict=True)==p and p.is_relative_to(base) and sha(p.read_bytes())==pin,'wrong asset')
    return len(inventory)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--freeze':
        blob = gzip.compress(encode(generate(Path(sys.argv[2])))+b'\n',mtime=0)
        with (HERE/'plan.json.gz').open('xb') as out:
            out.write(blob)
    else:
        need(len(sys.argv)==1,'unexpected arguments')
    jobs,pilot,pin = verified()
    print(pin,len(jobs),pilot)
