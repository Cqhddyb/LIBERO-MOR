"""Bind temporal controls to the five recorded lift episodes. No launcher or simulator."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-457-rua-gripper-semantics'
sys.path.insert(0, str(OLD))
import reader457 as prior
from reader457 import run, g, a, canonical, digest, source, need, read
from run457 import rt, host, save, sha, np
import vla_diag_rua_block_time as channel

VERSION = 'rua-private-block-time-v1'
MODES = channel.MODES[1:]


def dependencies():
    paths = [Path(__file__), Path(channel.__file__), Path(g.grip.__file__), Path(g.__file__),
             Path(run.__file__), Path(prior.__file__), Path(host.__file__), Path(g.prev.__file__),
             g.prev.OLD/'evidence446.py', Path(a.run.__file__), Path(rt.__file__)]
    return {p.resolve().relative_to(g.ROOT).as_posix(): source(p) for p in paths}


def panel():
    old = read(OLD/'plan.json')
    need(digest(old)==run.PLAN and source(OLD/'run457.py')==prior.RUNNER, 'earlier controls changed')
    scene, rows = g.verify(old)
    used = {g.key(old['start'], u['motion']['commands']) for *_, u in rows}
    used.update(old['unique_treatments'])
    need(len(used)==15, 'reference or prior treatment count')
    return old, scene, rows, used


def unique(seen, key):
    need(key not in seen, 'same initial state and tape; never reissue')
    seen.add(key)


def build(store):
    old, scene, rows, used = panel()
    need(store.is_dir() and store.resolve(strict=True)==store and not store.is_relative_to(g.ROOT)
         and not os.path.lexists(store/'STOP') and old['stack']==g.stack(), 'wrong store or stack')
    entries, tapes = [], {}
    for i, row in enumerate(rows):
        model, job, h, ref = row
        x = g.bytes_in(store, scene, row)
        branches = [channel.transform(x, h, mode) for mode in MODES]
        for sl, writer, _ in channel.segments(len(x), h, 'both'):
            need(branches[MODES.index(writer)][sl].tobytes()==branches[-1][sl].tobytes(), 'incoherent crossover')
        for mode, y in zip(MODES, branches, strict=True):
            change = channel.verify(x, y, h, mode)
            key = g.key(old['start'], change['commands'])
            unique(used, key)
            tapes[key] = y.tobytes()
            parts = [{k:channel.commitment(value) for k,value in
                      [('applied',z),('axes',z[:,:6]),('grip',z[:,6])]} for z in np.split(y, 28)]
            entries.append(dict(index=i, model=model, role=job['role'], key=key, witness=digest(ref),
                                change=change, chunks=parts))
    plan = dict(version=VERSION, host=old['host'], stack=old['stack'], sources=dependencies(), reference=g.prev.PRIOR,
                previous=run.PLAN, start=old['start'], steps=280, hz=20, wall_ns=a.task.WALL_NS,
                entries=entries, unique_treatments=list(tapes))
    return plan, tapes


def verify(plan):
    old, scene, rows, used = panel()
    need(plan['version']==VERSION and plan['previous']==run.PLAN and plan['sources']==dependencies()
         and all(plan[k]==old[k] for k in ('reference','start','steps','hz','wall_ns','host','stack'))
         and len(plan['entries'])==len(rows)*3==15, 'changed protocol')
    for n, entry in enumerate(plan['entries']):
        i, k = divmod(n, 3)
        model, job, h, ref = rows[i]
        c = entry['change']
        mode = MODES[k]
        schedule = list(channel.segments(280, h, mode))
        selected = sum(sl.stop-sl.start for sl, _, yes in schedule if yes)
        count = {w:sum(role==w for _,role,_ in schedule) for w in ('direct','skill')}
        need((entry['index'],entry['model'],entry['role'],entry['witness'])==(i,model,job['role'],digest(ref))
             and (c['mode'],c['width'],c['rows'],c['last_width'],c['blocks'])==(mode,h,280,279%h+1,count)
             and c['source']==ref['motion']['commands'] and c['selected_rows']==selected
             and c['grip']==plan['entries'][3*i]['change']['grip'] and 0<=c['max_mean_error']<=2**-25
             and 0<=c['max_abs']<=2 and entry['key']==g.key(old['start'],c['commands']), 'assignment drift')
        unique(used, entry['key'])
        for field in ('numeric', 'bytes_changed'):
            ticks, first = c[field]['ticks'], c[field]['first']
            need(type(ticks) is int and 0<=ticks<=selected and (first is None if not ticks else
                 type(first) is int and any(sl.start<first<=sl.stop and yes for sl,_,yes in schedule)), 'changes')
        need(c['numeric']['ticks']<=c['bytes_changed']['ticks'], 'missing byte difference')
        for b, orig in zip(entry['chunks'],ref['commitments'],strict=True):
            need(set(b)=={'axes','grip','applied'} and all(a.valid(v) for v in b.values())
                 and orig['grip']==b['grip'], 'changed grip')
        if mode=='both':
            for name in ('bytes_changed','numeric'):
                need(c[name]['ticks']==sum(item['change'][name]['ticks'] for item in plan['entries'][n-2:n]),
                     'non-additive command changes')
    need(plan['unique_treatments']==[r['key'] for r in plan['entries']], 'keys')
    return scene, rows


def check_unit(entry, row, unit):
    _, job, _, ref = row
    motion, blocks, proof = unit['motion'], unit['blocks'], unit['replay']
    need(set(unit)=={'motion','blocks','replay','elapsed_ns'} and set(motion)==set(ref['motion']) and
         motion['start']==ref['motion']['start'] and motion['key']==entry['key'] and
         motion['commands']==entry['change']['commands'] and motion['sim_us']==14000000 and
         len(motion['signals'])==280 and len(blocks)==28 and motion['delivered']==[b['applied'] for b in blocks]
         and 0<unit['elapsed_ns']<a.task.WALL_NS and 0<proof['replay_ns']<a.task.WALL_NS and
         proof['replayed']==digest(motion) and proof['attested']==digest([digest(motion),blocks]), 'bad replay')
    for b, frozen, base in zip(blocks, entry['chunks'], ref['commitments'], strict=True):
        need(set(b)==set(base) and all(a.valid(v) for v in b.values()) and b['grip']==base['grip'] and
             all(b[k]==v for k,v in frozen.items()), 'chunk changed')
    a.host.judge(motion['signals'], job['role'])


if __name__=='__main__':
    plan = read(HERE/'plan.json')
    verify(plan)
    print('frozen:', digest(plan), len(plan['unique_treatments']))
