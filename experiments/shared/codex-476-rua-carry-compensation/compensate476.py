"""Plan and verify a complete (loss x compensation) support table. Never run the simulator."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = HERE.parent/'codex-475-atlas-relational-carry'
sys.path[:0] = [str(HERE), str(OLD), str(ROOT/'scripts')]
import carry475 as parent
import audit475 as second
import vla_diag_rua_carry_compensation as card
from carry475 import task, valid, read, save, need, digest, canonical, source
from vla_diag_pair_host import sha

PILOT = 'c3127858bbdfc8dce7c25cef8892c8b59f4757ae91633bc5d929c022ce0382ba'
VIEWS = [(0,'agentview'), (0,'robot0_eye_in_hand'), (125,'agentview'), (146,'agentview'),
         (146,'robot0_eye_in_hand')]


def original():
    p = parent.locked()
    report = parent.check(p, 'pilot')
    need(digest(report) == PILOT == digest(second.audit('pilot')) and report['eligible'] == [1,6,8,15],
         'incomplete or changed pilot')
    doc = parent.ref.read(OLD/'pilot.json.gz')
    need(report['evidence'] == digest(doc), 'wrong qualification')
    return {g['index']:g for g in doc['groups'] if g['index'] in report['eligible']}


def sources():
    paths = [Path(__file__), HERE/'physical476.py', Path(card.__file__), Path(second.__file__)]
    return {**parent.locked()['sources'], **{p.relative_to(ROOT).as_posix():source(p) for p in paths}}


def identities(key):
    need(valid(key), 'bad physical identity')
    return [key, digest(['world-reset',key]), digest(['replay',key])]


def keys(plan):
    return ['batch-'+digest(plan)] + [k for e in plan['jobs'] for k in identities(e['key'])]


def skill(store, u):
    m = u['motion']
    f = store/m['key']
    raw = (f/'applied.bin').read_bytes()
    need(f.resolve(strict=True) == f and read(f/'issued.spent') == m['key'] and read(f/'verified.json') == u and
         read(f/'measured.json') == {k:u[k] for k in ('motion','wall_ns')} and sha(raw) == m['commands'] and
         read(f/'replay.spent') == dict(motion=digest(m),commands=sha(raw)), 'qualification original mismatch')
    return raw


def validate(plan, groups):
    need(plan['version'] == card.VERSION and plan['pilot'] == PILOT and plan['sources'] == sources() and
         plan['host'] == parent.host_pin() and plan['views'] == [list(q) for q in VIEWS], 'wrong environment')
    grid = [(i,j,lost,b) for i in groups for j in range(4) for lost in card.LOSSES for b in (False, True)]
    previous = {u['motion']['commands'] for g in groups.values() for u in g['units']}
    corners = {}
    for (i,j,lost,patch), job in zip(grid, plan['jobs'], strict=True):
        spec = task.generate(i,j)[0]
        proof, g = job['proof'], groups[i]
        start = digest(g['screens'][0]['start'])
        ref = g['units'][j]['motion']
        need(set(proof) == {'source','delivered','prefix','nonplanar','changed'} and
             all(valid(proof[k]) for k in ('source','delivered','prefix','nonplanar')) and
             proof['changed'] == list(range(129,129+lost))+(list(range(146,154)) if patch else []) and
             ref['commands'] == proof['source'] and start == ref['start'] and proof['delivered'] not in previous,
             'weak delivery proof or repeated treatment')
        expected = dict(index=i, role=j, request=spec['request'], bddl=spec['bddl'], lost=lost, patch=patch,
                        key=digest([start,proof['delivered']]), start=start, proof=proof)
        need(canonical(job) == canonical(expected), 'changed assignment')
        previous.add(proof['delivered'])
        corners.setdefault((i,j), []).append(proof)
    for arms in corners.values():
        a,b,c,d = [r['prefix'] for r in arms]
        need(a == b and c == d and a != c and len({r['nonplanar'] for r in arms}) == 1, 'prefix or other channel drift')
    need(len(keys(plan)) == len(set(keys(plan))) == 193, 'wrong identity count')


def build(store):
    groups = original()
    jobs, tapes = [], {}
    for i,g in groups.items():
        for j in range(4):
            spec = task.generate(i,j)[0]
            raw = skill(store,g['units'][j])
            start = digest(g['screens'][0]['start'])
            for lost in card.LOSSES:
                for patch in (False,True):
                    tape, proof = card.intervene(raw,lost,patch)
                    key = digest([start,sha(tape)])
                    need(key not in tapes, 'identical physical input')
                    tapes[key] = tape
                    jobs.append(dict(index=i, role=j, request=spec['request'], bddl=spec['bddl'], start=start,
                                     lost=lost, patch=patch, key=key, proof=proof))
    plan = dict(version=card.VERSION, pilot=PILOT, sources=sources(), host=parent.host_pin(),
                views=[list(q) for q in VIEWS], jobs=jobs)
    validate(plan,groups)
    return plan, groups, tapes


def check_unit(job, u, screen):
    """Delivery checks, not a scoring pass. Keep both arms even when both fail."""
    m = u['motion']
    need(set(u) == {'motion','wall_ns','replayed','replay_ns','views','prefix_states','camera_ns','screen'} and
         set(m) == {'states','raw','commands','key','signals','start','sim_us'} and
         u['screen'] == digest(screen) and u['replayed'] == digest(m) and m['key'] == job['key'] and
         m['start'] == job['start'] == digest(screen['start']) and m['commands'] == job['proof']['delivered'] and
         len(m['signals']) == task.TICKS and type(m['sim_us']) is int and m['sim_us'] == 14_000_000 and
         all(type(u[k]) is int and 0 < u[k] < task.WALL_NS for k in ('wall_ns','replay_ns','camera_ns')) and
         u['camera_ns'] < u['wall_ns'] and len(u['views']) == 3 and len(set(u['views'])) == 3 and
         all(valid(k) for k in [*u['views'],u['prefix_states'],m['states'],m['raw']]), 'unverified handoff')


def pair_check(a, b):
    need(a['views'] == b['views'] and a['screen'] == b['screen'] and a['prefix_states'] == b['prefix_states'] and
         a['motion']['signals'][:146] == b['motion']['signals'][:146] and
         a['motion']['commands'] != b['motion']['commands'], 'not the same observation or not distinct')


def support(plan, groups, doc):
    validate(plan, groups)
    need(doc['plan'] == digest(plan) and set(doc) == {'plan','units'}, 'wrong physical table')
    for n,(j,u) in enumerate(zip(plan['jobs'],doc['units'],strict=True)):
        check_unit(j,u,groups[j['index']]['screens'][0])
        if n%2:
            pair_check(doc['units'][n-1],u)
        if n%4 == 3:
            a, b = doc['units'][n-2], u
            need(a['views'][0] == b['views'][0] and a['views'][1:] != b['views'][1:], 'unresolved visual dose')
    return digest(doc)
