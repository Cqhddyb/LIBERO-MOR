"""Build a self-contained, evaluator-only process kit from checked-in qualification evidence."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPTS = ROOT/'scripts'
sys.path[:0] = [str(HERE), str(SCRIPTS)]
import vla_diag_process_quartets as kit
from vla_diag_process_quartets import canonical, pin, need

FILES = ('vla_diag_process_quartets.py', 'vla_diag_atlas.py', 'vla_diag_atlas_contact_count.py',
         'vla_diag_atlas_lift_return.py')
BASE = '500bf1d2c664135ae78d4cf85604974fe98fbc1f351aeac6b8474070b6d4cfa2'


def bytes_of(x):
    return (canonical(x)+'\n').encode('ascii')


def qualified():
    import vla_diag_rua_lift as lift
    import vla_diag_contact_host as contact
    sources = dict(zip(kit.PANELS, (contact.catalog(), lift.catalog()), strict=True))
    pins = {'410':sources['410']['qualification'], '438':pin(sources['438']['qualification'])}
    groups = []
    for panel, source in sources.items():
        for s in source['starts']:
            g = kit.entry(panel, s['index'], pin(s['screen']))
            need(g['id'] == s['id'] and g['seed'] == s['seed'] and g['items'] == s['items'] and
                 all([j[x] for j in g['jobs']] == s[y] for x, y in
                     [('request','requests'), ('bddl','bddl'), ('meaning','meanings')]), 'qualification projection')
            groups.append(g)
    cat = dict(version=kit.VERSION, qualifications=pins, groups=groups)
    kit.validate(cat)
    return cat


def sample(cat, g):
    import vla_diag_rua_lift as lift
    import vla_diag_contact_host as contact
    index = g['index']
    panel = g['panel']
    if panel == '410':
        phase, = [k for k, v in contact.ref.PHASES.items() if index in v]
        trial, = [r for r in contact.ref.verify(phase)['records'] if r['index'] == index]
        units = trial['arms']
    else:
        phase, = [k for k, v in lift.ref.PHASES.items() if index in v]
        doc = lift.ref.ref.read(lift.QUAL/(phase+'.json.gz'))
        trial, = [r for r in doc['groups'] if r['index'] == index]
        units = trial['units']
    need(len(units) == 5 and {pin(pic) for pic in trial['screens']} == {g['screen']}, 'wrong example reset')
    qualifier = cat['qualifications'][panel]
    actor = pin(['qualification', qualifier])
    rows = []
    for j, u in enumerate(units):
        m = u['motion']
        need(u['replayed'] == pin(m) and m['start'] == pin(trial['screens'][0]['start']), 'unknown replay')
        row = dict(binding=kit.binding(g, j%4), signals=m['signals'], sim_us=m['sim_us'])
        if j < 4:
            rows.append(dict(row, actor=actor))
    active = dict(catalog=pin(cat), group=g['id'], actor=actor, rows=rows)
    result = dict(qualification=qualifier, active=active, stationary=row)
    return result, kit.example(cat, g, result)


def coverage(cat):
    import vla_diag_atlas_process_coverage as old
    report = dict(version='atlas-process-inventory-v2', **old.inventory())
    need(pin(report) == BASE, 'different 425 snapshot')
    past = old.old.load()[0]['rows'] + old.expand('contacts', old.rua.catalog('contacts'))
    new = []
    contacts = set()
    intent = set()
    for g in cat['groups']:
        panel = g['panel']
        targets = []
        for job in g['jobs']:
            x, bddl = kit.PANELS[panel].generate(g['index'], job['role'])
            r = dict(surface=g['surface'], seed=g['seed'], request=x['request'], items=x['items'],
                     **old.fields(bddl, x['instruction']))
            targets.append(r)
            if panel == '410':
                contacts.add(r['request'])
                verb, obj = 'touch', x['semantic'][0]
            else:
                verb, obj, _ = x['semantic']
                new.append(dict(r, source='438', meaning=(tuple(x['semantic']),)))
            intent.add((verb, obj))
        need(old.matched(targets), 'not a language-only group')
    need(contacts == {r['request'] for r in past if r['source'] == '410'}, 'incorrect contact subset')
    for key in (lambda r:r['request'], lambda r:r['seed'], lambda r:r['physical'], old.old.graph):
        need(set(map(key, past)).isdisjoint(map(key, new)), 'overlapping panels')
    merged = past+new
    names = {old.old.start(r) for r in merged}
    meanings = {old.meaning(r) for r in past} | {r['meaning'] for r in new}
    goals = {(old.old.start(r), old.meaning(r) if r['source'] != '438' else r['meaning']) for r in merged}
    need(len(merged) == len(goals) == len({r['request'] for r in merged}) and
         len(names) == report['union']['starts']+len(new)//4, 'alias or partial crossing')
    union = dict(requests=len(merged), starts=len(names), meanings=len(meanings),
                 graphs=len({old.old.graph(r) for r in merged}), surfaces=len({r['surface'] for r in merged}))
    matched = report['continuous']['identical_except_instruction']
    return dict(base=BASE, union=union, language_only=dict(starts=matched['starts']+len(new)//4,
                requests=matched['requests']+len(new)), added_requests=len(new),
                kit=dict(starts=len(cat['groups']), requests=len(contacts)+len(new),
                         verbs=len({v for v, _ in intent}), ignoring_quantity=len(intent),
                         meanings=len({(g['panel'], tuple(j['meaning'])) for g in cat['groups'] for j in g['jobs']})),
                model_score=None, independent_rooms=None, additional_perturbation_trials=0)


def package(files):
    out = BytesIO()
    with ZipFile(out, 'w') as z:
        for name, data in sorted(files.items()):
            need('/' not in name and '\\' not in name and not name.startswith('.'), 'unsafe filename')
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    return out.getvalue()


def smoke(files, cat, examples):
    # Only execute reconstructed, local sources; never import from a supplied archive.
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, data in files.items():
            (base/name).write_bytes(data)
        def run(*args):
            return subprocess.check_output([sys.executable, '-B', '-I', '-S', FILES[0], '--pin', pin(cat), *args],
                                           cwd=base, timeout=60)
        need(json.loads(run('list')) == [g['id'] for g in cat['groups']], 'list drift')
        for group, meta in examples.items():
            need(json.loads(run('example', group, meta['file'], meta['seal'])) == meta['result'], 'example drift')
            g = kit.validate(cat)[group]
            run('export', group, group)
            need(all(sha256((base/group/f'{j}.bddl').read_bytes()).hexdigest() == task['bddl']
                     for j, task in enumerate(g['jobs'])), 'wrong BDDL bytes')
            batch = json.loads(files[meta['file']])['active']
            (base/'receipt.json').write_bytes(bytes_of(batch))
            scored = json.loads(run('score', group, 'receipt.json', pin(batch), batch['actor']))
            need(not scored['certified'] and scored['strict'] == 4, 'bad isolated rejudging')


def build():
    cat = qualified()
    files = {name:(SCRIPTS/name).read_bytes().replace(b'\r\n', b'\n') for name in FILES}
    files['catalog.json'] = bytes_of(cat)
    examples = {}
    commands = []
    for panel in kit.PANELS:
        g = next(r for r in cat['groups'] if r['panel'] == panel)
        doc, result = sample(cat, g)
        key = g['id']
        filename = key+'.json'
        examples[key] = dict(file=filename, seal=pin(doc), result=result)
        files[filename] = bytes_of(doc)
        commands.append(f'python -B -I -S {FILES[0]} --pin {pin(cat)} example {key} {filename} {pin(doc)}')
    for lang in ('en', 'zh'):
        name = 'HOWTO.'+lang+'.md'
        text = (HERE/name).read_text(encoding='utf8').replace('CATALOG_PIN', pin(cat)).replace('EXAMPLES', '\n'.join(commands))
        files[name] = text.encode('utf8')
    raw = package(files)
    smoke(files, cat, examples)
    return raw, dict(sha256=sha256(raw).hexdigest(), size=len(raw), files=sorted(files),
                     catalog=pin(cat), examples=examples, coverage=coverage(cat))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--build', type=Path)
    how.add_argument('--verify', type=Path)
    how.add_argument('--export', type=Path, help='Write a new copy only after checking the committed receipt')
    how.add_argument('--check', action='store_true')
    args = cli.parse_args()
    data, card = build()
    receipt = HERE/'release.json'
    if args.build:
        need(not receipt.exists(), 'already frozen; use --verify or --check')
        with args.build.open('xb') as out:
            out.write(data)
        with receipt.open('xb') as out:
            out.write(bytes_of(card))
    if args.verify:
        need(data == args.verify.read_bytes(), 'wrong archive')
    need(receipt.read_bytes().replace(b'\r\n', b'\n') == bytes_of(card), 'changed public release')
    if args.export:
        with args.export.open('xb') as out:
            out.write(data)
    print(pin(card), canonical(card))
