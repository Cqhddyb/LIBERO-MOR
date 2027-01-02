"""Freeze a two-start positive control. Tape creation requires the trusted development ledger."""
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0]=[str(HERE),str(SCRIPTS)]
import vla_diag_rua_carry as carry
from vla_diag_rua_carry import canonical, digest, need, read, save, source, task, valid
from vla_diag_pair_host import sha

GROUPS = (0,3)
ROUTES = ('direct','hybrid','endpoint')
PANEL = 'loaded-carry'
VERSION = 'carry-first-direct-block-v1'


def actor(mode):
    raw = (HERE/'fixture480.py').read_bytes().replace(b'\r\n',b'\n')
    anchor = b"MODE = 'fixture'"
    need(mode in ROUTES and raw.count(anchor)==1,'unexpected participant')
    return raw.replace(anchor,f'MODE = {mode!r}'.encode('ascii'))


def originals(cat):
    source_doc = carry.ref.ref.read(carry.QUAL/'rest.json.gz')
    need(digest(source_doc)==read(carry.QUAL/'rest.seal.json')['evidence'] and
         cat['qualification']['rest']==carry.REST, 'unconfirmed controls')
    witnesses = {g['index']:g for g in source_doc['groups'] if g['index'] in GROUPS}
    rows = []
    for i in GROUPS:
        s, = [s for s in cat['starts'] if s['index']==i]
        g = witnesses[i]
        need(s['screen']==g['screens'][0] and s['room']=='main' and i not in carry.ref.PILOT, 'wrong scope')
        for j,u in enumerate(g['units'][:4]):
            job = task.generate(i,j)[0]
            m = u['motion']
            need(s['requests'][j]==job['request'] and digest(m)==u['replayed'] and
                 m['start']==digest(s['screen']['start']) and m['key']==carry.ref.group(i)['keys'][j], 'wrong demo')
            rows.append(dict(index=i,role=j,request=job['request'],text=sha(job['instruction'].encode()),
                             key=m['key'],start=m['start'],motion=digest(m),source=m['commands']))
    need(len({r['text'] for r in rows})==len(rows)==8, 'ambiguous instruction')
    return rows


def authorized_tape(store,spec):
    folder = store/spec['key']
    need(spec['index'] in GROUPS and folder.resolve(strict=True)==folder and
         read(folder/'issued.spent')==spec['key'], 'not a development demo')
    u = read(folder/'verified.json')
    m = u['motion']
    need(digest(m)==spec['motion']==u['replayed'] and m['commands']==spec['source'] and
         read(folder/'measured.json')==dict(motion=m,wall_ns=u['wall_ns']) and
         read(folder/'replay.spent')==dict(motion=digest(m),commands=spec['source']), 'unverified demo')
    raw = (folder/'applied.bin').read_bytes()
    need(sha(raw)==spec['source'],'tape mismatch')
    return raw


def transform(raw):
    need(len(raw)==7840,'not 280 commands')
    full = []
    for axes,grip in struct.iter_unpack('<24s4s',raw):
        values = struct.unpack('<7f',axes+grip)
        need(all(math.isfinite(t) and abs(t)<=1 for t in values),'invalid command')
        rounded = struct.unpack('<6e',struct.pack('<6e',*values[:6]))
        full.append(struct.pack('<6f',*rounded)+grip)
    end = list(full)
    for t in range(140,150):
        end[t] = full[149][:24]+full[t][24:]
    need(len({raw,b''.join(full),b''.join(end)})==3 and full[140]!=end[140], 'duplicate or ineffective control')
    return b''.join(full),b''.join(end)


def signature(tape):
    band = tape[140*28:150*28]
    return dict(commands=sha(tape),switch_block=sha(band),
                switch_axes=sha(b''.join(a for a,b in struct.iter_unpack('24s4s',band))))


def build(store,cat):
    rows = originals(cat)
    data = bytearray(b''.join(bytes.fromhex(r['text']) for r in rows))
    for r in rows:
        full,end = transform(authorized_tape(store,r))
        data.extend(full)
        r.update(full=signature(full),endpoint=signature(end),
                 grip=sha(b''.join(b for a,b in struct.iter_unpack('24s4s',full[3920:4200]))))
    return bytes(data),register(cat,sha(data),rows)


def motion_keys(rows):
    return [digest([r['start'],r[mode]['commands']]) for r in rows for mode in ('full','endpoint')]


def register(cat,config,rows):
    for origin,x in zip(originals(cat),rows,strict=True):
        need({k:v for k,v in x.items() if k not in ('grip','full','endpoint')}==origin and valid(x['grip']),
             'incorrect source or channel')
        f,e = x['full'],x['endpoint']
        need(set(f)==set(e)=={'commands','switch_block','switch_axes'} and
             all(valid(f[k]) and valid(e[k]) and f[k]!=e[k] for k in e), 'no intervention')
    need(len({r[k]['commands'] for r in rows for k in ('full','endpoint')} | {r['source'] for r in rows})==24 and
         len(set(motion_keys(rows)))==16, 'aliased sequence')
    ids = [f'475-{i:02d}' for i in GROUPS]
    names = {mode:sha(actor(mode)) for mode in ROUTES}
    plans = {m:carry.freeze(cat,ids,names[m],None if m=='direct' else names['direct'],config,10) for m in ROUTES}
    need(len({j['key'] for p in plans.values() for j in p['jobs']})==24, 'overlapping identity')
    paths = [Path(__file__), HERE/'audit480.py', SCRIPTS/'vla_diag_rua_matched_delivery.py',
             SCRIPTS/'vla_diag_rua_load_window.py']
    return dict(version=VERSION,order=list(ROUTES),config=config,rows=rows,plans=plans,
                contents=digest(motion_keys(rows)),code={f.name:source(f) for f in paths})


def verify_plan(cat,reg):
    need(canonical(reg)==canonical(register(cat,reg['config'],reg['rows'])), 'changed registration or software')
