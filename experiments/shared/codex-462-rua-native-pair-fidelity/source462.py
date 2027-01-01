"""Pin the 459 provenance and the public 560-tick RUA transport audit."""
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-459-atlas-oft-native-pairs'
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(PREV),str(SCRIPTS)]
import first459 as orig
import vla_diag_rua_stream_audit as audit
from vla_diag_rua_stream_audit import need, source, sha, digest, canonical, fixed, ROUTES, VERSION, PROFILE
from vla_diag_atlas_receipts import load

ORIGINAL = 'de14f4c7e2f9230a0f5a5c5ed2d9ee1ef65207224911a6a4900295857dbda03a'


def provenance(kit):
    doc = load((PREV/'pair.json').read_bytes())
    need(orig.PAIR==digest(doc)==ORIGINAL,'unregistered source')
    orig.check(kit,doc)
    plan,roster = orig.host.roster(kit)
    out = []
    for x,(t,record,_) in zip(doc['rows'],roster,strict=True):
        text = record['task']['instruction']
        tr = x['receipt']['transport']
        need(tr['wire_views']==record['expected']['rgb'] and t==x['receipt']['ticket'],'wrong observation')
        manifest = dict(episode=t['key'],ticks=plan['ticks'],width=plan['horizon'],first_rgb=tr['wire_views'],
                        instruction=sha(text.encode('utf8')),packets=tr['packets'],commands=tr['actions'])
        out.append((manifest,text))
    return out


def freeze(kit,bindings):
    prior = provenance(kit)
    files = [Path(__file__).resolve(),fixed.HELPER,PREV/'first459.py']
    files += [SCRIPTS/('vla_diag_'+name+'.py') for name in (
        'rua_stream_audit','rua_fixture','rua_motor_parity','rua_native_window','rua_recorded_motor',
        'rua_native_codec','rua_hybrid','rua_deadline','rua_open_control','lift_native','pair_runtime','pair_worker')]
    sources = {f.name:source(f) for f in files}
    rows = []
    for (manifest,_),b in zip(prior,bindings,strict=True):
        need(manifest['ticks']==560 and manifest['width']==8 and b['manifest']==digest(manifest) and
             b['commands']==manifest['commands'],'changed native stream')
        keys = {name:digest([VERSION,manifest['episode'],name]) for name in ROUTES}
        rows.append(dict(episode=manifest['episode'],binding=b,keys=keys))
    need(len(rows)==2 and len({k for x in rows for k in x['keys'].values()})==6,'incorrect source coverage')
    return dict(protocol=VERSION,profile=PROFILE,original=ORIGINAL,source=sources,routes=list(ROUTES),rows=rows)


def example(kit):
    plan = load((HERE/'plan.json').read_bytes())
    seal = load((HERE/'seal.json').read_bytes())
    packed = (HERE/'routes.json.gz').read_bytes()
    need(sha(packed)==seal['compressed'],'changed archive')
    report = load(gzip.decompress(packed))
    need(digest(plan)==seal['plan']==report['plan'] and digest(report)==seal['report'] and
         canonical(plan)==canonical(freeze(kit,[x['binding'] for x in plan['rows']])), 'wrong plan or seal')
    checked = []
    for item,row in zip(plan['rows'],report['rows'],strict=True):
        need(row['width']==8,'wrong action horizon')
        checked.append(audit.verify(row,item['binding']))
    return checked
