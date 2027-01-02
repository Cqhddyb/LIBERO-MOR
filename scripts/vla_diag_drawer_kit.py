"""Export calibrated drawer-return pairs; rejudge complete external host logs, not policy self-reports."""
import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZIP_STORED, ZipFile, ZipInfo

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import vla_diag_atlas_drawer_excursion as task
from vla_diag_atlas_drawer_excursion import canonical, need

VERSION = 'atlas-drawer-pairs-v1'
CATALOG = '1e60ce4c264d2215d9578e5f7dcd74b742e477de63e544e11c68f3cdb945c5bf'
TRACKS = ('policy','direct','hybrid')
FILES = ('vla_diag_drawer_kit.py','vla_diag_atlas_drawer_excursion.py','vla_diag_atlas_drawer_aperture.py',
         'vla_diag_atlas_slide.py','vla_diag_atlas.py')
COLUMNS = ['top_um','middle_um','bottom_um','butter_shift_um','butter_rotation_mdeg',
           'contact_mask','original_support','native_guard']


def pin(x):
    return sha256(canonical(x).encode('ascii')).hexdigest()


def checked(x):
    return type(x) is str and len(x) == 64 and all(c in '0123456789abcdef' for c in x)


def load(path):
    def unique(kv):
        obj = dict(kv)
        need(len(obj) == len(kv), 'duplicate JSON field')
        return obj
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def save(path, obj):
    with path.open('xb') as f:
        f.write((canonical(obj)+'\n').encode('ascii'))


def catalog():
    here = SCRIPTS/'drawer_catalog.json.gz'
    data = here.parent if here.is_file() else SCRIPTS.parent/'experiments/shared/codex-498-atlas-drawer-excursion'
    cat = json.loads(gzip.decompress((data/'drawer_catalog.json.gz').read_bytes()))
    need(pin(cat) == CATALOG and cat['version'] == VERSION, 'catalog differs from qualified roster')
    for s in cat['starts']:
        for j, job in enumerate(s['requests']):
            original, text = task.generate(s['index'], j)
            need(canonical(job) == canonical(original), 'changed generator')
            if here.is_file():
                need((data/(job['request']+'.bddl')).read_bytes() == text.encode('ascii'), 'changed BDDL')
    return cat, data


def export(path):
    cat, data = catalog()
    files = {f:(SCRIPTS/f).read_bytes().replace(b'\r\n',b'\n') for f in FILES}
    files['drawer_catalog.json.gz'] = (data/'drawer_catalog.json.gz').read_bytes()
    files['README.md'] = (data/'README.md').read_bytes().replace(b'\r\n',b'\n')
    for s in cat['starts']:
        for j, job in enumerate(s['requests']):
            files[job['request']+'.bddl'] = task.generate(s['index'],j)[1].encode('ascii')
    buf = BytesIO()
    with ZipFile(buf,'w',compression=ZIP_STORED) as archive:
        for name, content in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system, info.external_attr = 3, 0o100644 << 16
            archive.writestr(info,content)
    raw = buf.getvalue()
    with path.open('xb') as f:
        f.write(raw)
    return dict(sha256=sha256(raw).hexdigest(), files=len(files), requests=2*len(cat['starts']), catalog=CATALOG)


def register(cat, actor, track):
    need(checked(actor) and track in TRACKS, 'need policy/config SHA-256 and a defined track')
    jobs = []
    for s in cat['starts']:
        for job in s['requests']:
            key = pin([VERSION,actor,track,job['request']])
            jobs.append(dict(key=key, request=job['request'], bddl=job['bddl'], screen=pin(s['screen'])))
    return dict(version=VERSION, actor=actor, track=track, catalog=CATALOG, jobs=jobs)


def evaluate(cat, plan, expected, raw):
    need(canonical(plan) == canonical(register(cat,plan['actor'],plan['track'])) and pin(plan) == expected,
         'plan does not match independent commitment')
    need(set(raw) == {'plan','trials'} and raw['plan'] == expected and type(raw['trials']) is list and
         len(raw['trials']) == len(plan['jobs']), 'need all paired trials exactly once')
    rows, pairs = [], []
    for n, (job, item) in enumerate(zip(plan['jobs'],raw['trials'],strict=True)):
        s, j = cat['starts'][n//2], n%2
        need(set(item) == set(job) | {'signals','commands','sim_us','control_wall_ns','policy_wait_ns'} and
             all(item[k] == job[k] for k in job) and checked(item['commands']) and
             type(item['sim_us']) is int and item['sim_us'] == 14_000_000 and
             all(type(item[k]) is int for k in ('control_wall_ns','policy_wait_ns')) and
             0 <= item['policy_wait_ns'] <= item['control_wall_ns'] and 0 < item['control_wall_ns'] < task.WALL,
             'wrong job, initial screen, action commitment or clock')
        grades = [task.score(s['screen']['start']['q_um'], c, item['signals']) for c in (0,1)]
        g, foil = grades[j], grades[1-j]
        control_matches = [name for name, trace in zip(('four','eight','idle'),s['controls'],strict=True)
                           if trace == item['signals']]
        rows.append(dict(index=s['index'], goal_um=task.DEPTHS[j], request=job['request'], grade=g,
                         matches_qualification_signals=control_matches, foil_strict=foil['strict'],foil_low_impact=foil['low_impact'],
                         control_wall_ns=item['control_wall_ns'], policy_wait_ns=item['policy_wait_ns'],
                         wall_minus_sim_ns=item['control_wall_ns']-item['sim_us']*1000))
        if j:
            pairs.append(dict(index=s['index'], surface=s['requests'][0]['surface'],
                cabinet=s['requests'][0]['cabinet'], same_commands=item['commands']==raw['trials'][n-1]['commands'],
                **{k:all(r['grade'][k] and not r['foil_'+k] for r in rows[-2:]) for k in ('strict','low_impact')}))
    return dict(source='external-host-log-only', verified_simulation=False, plan=expected, evidence=pin(raw),
                track=plan['track'], trials=len(rows), starts=len(pairs), rows=rows, pairs=pairs,
                matching_controls=sum(bool(r['matches_qualification_signals']) for r in rows),
                counts={k:sum(r['grade'][k] for r in rows) for k in
                    ('strict','low_impact','native_guard20','returned20','peak_ok','contact_both','restore_lost')},
                foil_counts={k:sum(r['foil_'+k] for r in rows) for k in ('strict','low_impact')},
                both={k:sum(x[k] for x in pairs) for k in ('strict','low_impact')},
                policy_wait_ns=sum(x['policy_wait_ns'] for x in rows),
                control_wall_ns=sum(x['control_wall_ns'] for x in rows),sim_ns=len(rows)*14_000_000_000)


def controls(cat):
    # These never pass through policy registration and have no model score.
    result = []
    for s in cat['starts']:
        for j, signals in enumerate(s['controls']):
            grades = [task.score(s['screen']['start']['q_um'], c, signals) for c in (0,1)]
            need([g['strict'] for g in grades] == [j==0,j==1] and (j!=2 or not any(g['low_impact'] for g in grades)),
                 'invalid qualification')
            g = grades[int(j==1)]
            result.append(dict(index=s['index'],arm=('four','eight','idle')[j],grade=g,
                               accepted=[z['strict'] for z in grades]))
    return dict(source='qualification-only',policy_score=None,catalog=CATALOG,starts=len(cat['starts']),
                requests=2*len(cat['starts']),controls=len(result),rows=result, columns=COLUMNS,
                nominal=sum(x['grade']['native_guard20'] for x in result),
                terminal=sum(x['grade']['returned20'] for x in result),
                active=sum(any(x['accepted']) for x in result if x['arm']!='idle'),
                idle=sum(any(x['accepted']) for x in result if x['arm']=='idle'))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='mode',required=True)
    modes.add_parser('example').add_argument('--text',action='store_true')
    modes.add_parser('export').add_argument('out',type=Path)
    reg = modes.add_parser('register')
    reg.add_argument('actor')
    reg.add_argument('track',choices=TRACKS)
    reg.add_argument('out',type=Path)
    score = modes.add_parser('score')
    score.add_argument('plan',type=Path)
    score.add_argument('log',type=Path)
    score.add_argument('--pin',required=True)
    args = cli.parse_args()
    cat, _ = catalog()
    if args.mode == 'example':
        doc = controls(cat)
        if args.text:
            print('Qualification only (no model scores). ' +
                  '{starts} starts, {requests} requests. End return {terminal}/{controls}, '.format(**doc) +
                  'active {active}/{requests}, idle {idle}/{starts}.'.format(**doc))
            return
    elif args.mode == 'export':
        doc = export(args.out)
    elif args.mode == 'register':
        plan = register(cat,args.actor,args.track)
        save(args.out,plan)
        doc = dict(plan=pin(plan),jobs=len(plan['jobs']))
    else:
        doc = evaluate(cat,load(args.plan),args.pin,load(args.log))
    print(canonical(doc))


if __name__ == '__main__':
    main()
