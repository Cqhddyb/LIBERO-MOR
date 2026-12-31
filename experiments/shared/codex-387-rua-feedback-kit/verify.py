"""Offline RUA feedback audit. Run inside the extracted bundle with python -B -I -S."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import sys

ROOT = Path(__file__).resolve().parent
SHARED = ROOT/'experiments/shared'
SOURCES = 'b9fd6bf2fa86073fbdcf1eac4d4182e27f7ee1261db3ab4e8c552b0b16b62c74'
PAGES = {'index.html': 'f996a06f95fe6718899b4d3b4711b0dc4b283d892308f03dff34fa82e12b2576',
         'README.md': '07b877eb9fa32b217f68fa98f7cdde5c11b48d7977e98749720f70f68a434198'}
ONLINE = 'e70e69b993e02c4dc596c155a0c3ea044ab173ecdccf32c724d25b0747283fa3'
INTENT = '65a82e3d24fd6ad72ca6277ce1c3073bfe86f55cd352d08d541fd293994260ea'
LOOKUP = 'cfab02a96407cfc7802bf21609ebbc0154485ee66d70078e637e99b38657597a'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(raw):
    return sha256(raw).hexdigest()


def checked(path):
    info = path.lstat()
    need(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
         'link or reparse point: '+path.name)
    return info


def member(root, name, checkout=False):
    path = root
    for item in name.split('/'):
        need(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', item) and not item.endswith('.'), 'unsafe name')
        path = path/item
        info = checked(path)
    need(stat.S_ISREG(info.st_mode) and info.st_size < 3_000_000, 'unexpected type or size: '+name)
    data = path.read_bytes()
    return data.replace(b'\r\n', b'\n') if checkout and not name.endswith('.gz') else data


def inventory(raw):
    need(digest(raw) == SOURCES, 'different source list')
    entries = json.loads(raw)['sha256']
    need(len(entries) == len(set(k.casefold() for k in entries)) == 91 and
         all(Path(k).name != 'release.json' and Path(k).suffix in {'.md','.gz','.json','.py','.html','.csv'}
             and re.fullmatch('[0-9a-f]{64}', v) for k, v in entries.items()), 'unexpected inventory')
    return {**entries, **PAGES, 'sources.json': SOURCES}


def validate_tree(root):
    # Check before adding any directories to the import path. Never follow a junction.
    files = inventory(member(root, 'sources.json'))
    expected = {*files, 'verify.py'}
    dirs = {parent.as_posix() for k in expected for parent in Path(k).parents}
    stack = [root]
    found = set()
    while stack:
        for path in stack.pop().iterdir():
            name = path.relative_to(root).as_posix()
            info = checked(path)
            if stat.S_ISDIR(info.st_mode):
                need(name in dirs, 'unlisted folder: '+name)
                stack.append(path)
            else:
                need(stat.S_ISREG(info.st_mode) and name in expected, 'unlisted member: '+name)
                found.add(name)
    need(found == expected, 'incomplete package')
    for name, expected_hash in files.items():
        need(digest(member(root, name)) == expected_hash, 'changed file: '+name)


def verify_examples():
    import vla_diag_rua_midreach_report as live
    import vla_diag_rua_route_consequences as routes
    import analyze381 as exposure
    import peer385
    import read383
    from vla_diag_rua_intent_host import panel, read, pin

    online, physical = live.example()
    need(pin(online) == ONLINE, 'online card drift')
    live.emit(live.STUDY/'report', live.artifacts(online, physical), True)
    baseline = {(r['index'], r['role'], r['event']): (r['keep'], r['redirect']) for r in physical}
    need(len(baseline) == 48, 'missing physical pairs')

    analysis, data = exposure.files(panel.DISTANCES)
    for name, raw in data.items():
        need(member(exposure.HERE, name) == raw, 'changed exposure data')
    controls = panel.controls()
    need(controls == read(panel.HERE/'controls.json'), 'changed reference selectors')
    for bank in 'AB':
        view = analysis['banks'][bank]['current']['all']
        test = controls['reference'][bank]
        need(view['correct'] == test['arm_matches']['passed'] == 48 and view['strict'] == 47 and
             test['changed_pairs']['both_correct'] == 0, 'shortcut control drift')
    need(controls['reference']['tracker_match']['changed_pairs']['both_correct'] == 32, 'bad positive control')

    need(read383.lock() == '99810d0dab42c9e1ae2bf44f1eea134924e80d3a6a7912bfee103ea24e8b3318', 'pilot drift')
    failure = read(peer385.parent.HERE/'admission-failure.json')
    need(failure['protocol'] == peer385.parent.lock() and failure['admission'] == 'failed' and
         failure['task_questions'] == 0 and failure['gate'] is None, 'wrong free-JSON status')
    ledger = read(routes.LEDGER)
    need(ledger['plan'] == peer385.registration() == read(peer385.HERE/'plan.json'), 'example identity drift')
    intent, questions = routes.intent.external(ledger, routes.PLAN, routes.SEAL)
    lookup, rows = routes.audit(ledger, routes.PLAN, routes.SEAL)
    need(pin(intent) == lookup['intent_digest'] == INTENT and pin(lookup) == LOOKUP, 'decision or route drift')
    live.emit(peer385.HERE/'report', routes.intent.artifacts(intent, questions), True)
    live.emit(SHARED/'codex-386-rua-route-consequences/report', routes.artifacts(lookup, rows), True)
    for mode in ('visual', 'sensor'):
        selected = [r for r in rows if r['access'] == mode and r['arm'] == r['intent']]
        joined = {(r['reset'], r['arm'], r['event']): (r['keep'], r['redirect']) for r in selected}
        need(len(selected) == 48 and joined == baseline, 'different branch or physical denominator')
    need(all(r['strict'] is None and r['prefix'] is None for r in rows if r['arm'] != r['intent']),
         'invalid continuation attributed to opposite intent')
    need(not {'torch', 'numpy', 'mujoco', 'libero', 'robosuite'} & set(sys.modules), 'unexpected runtime')
    return online, intent, lookup


def print_examples(online, intent, lookup):
    a, t = online['all'], online['clock_ns']
    print('ONLINE | 8B, paused simulation | strict {}/{}; rescued {}/{}; false alignment claims {}'.format(
          a['strict'], a['n'], a['rescued'], a['eligible_rescue'], a['claim_vs_last']['fp']))
    print('Clocks in seconds (camera and wait included in control):',
          ' '.join(f'{k}={t[k]/1e9:.3f}' for k in ('sim','wall','read','wait','replay')))
    print('CONTROL | image only: 48/48 matched decisions, 0/32 moved pairs; privileged text rule: 32/32')
    for mode in ('visual', 'sensor'):
        q, x = intent['results'][mode], lookup['routes'][mode]['all']
        print('DECISION | constrained 2B |', mode if mode == 'visual' else 'privileged tracker',
              '| moved pairs {}/32; static pairs {}/16; questions {}/96'.format(
                  q['changed_pairs']['both_correct'], q['static_pairs']['passed'], q['questions']['passed']))
        print('LOOKUP ONLY | rescued {}/{}; harmed {}/{}; selected strict {}/48; net vs keep {}'.format(
              x['effects']['rescued'], x['opportunities']['redirect_only'], x['effects']['harmed'],
              x['opportunities']['keep_only'], x['strict_passes'], x['net_vs_keep']))
    print('NO GRADE | stopped 8B pilot (reported 19 receipts, not reconstructed); free-JSON 2B failed admission.')
    print('Verified three reports. Open index.html. No new inference, simulation, or combined ranking.')


def participant(args):
    import vla_diag_rua_route_consequences as routes
    from vla_diag_rua_intent_host import read, pin
    source = args.ledger.resolve(strict=True)
    dest = args.out.resolve()
    need(not args.ledger.is_symlink() and source.is_file() and source.suffix == '.json' and
         source.stat().st_size < 2_000_000 and not source.is_relative_to(ROOT) and
         not dest.is_relative_to(ROOT) and not dest.exists() and not args.out.is_symlink(),
         'use an external JSON ledger and a new external output folder')
    doc, sample = read(source), read(routes.LEDGER)
    need(args.plan != routes.PLAN and args.seal != routes.SEAL and
         doc['plan']['policy'] != sample['plan']['policy'], 'example identity is reserved')
    card, questions = routes.intent.external(doc, args.plan, args.seal)
    # Every participant must have received exactly the reference input bytes. Individual
    # answers may coincide, but relabeling a published, timed exchange is not a new run.
    for fresh, prior in zip(doc['records'], sample['records'], strict=True):
        a, b = fresh['turn'], prior['turn']
        need(a['packet'] == b['packet'] and a != b, 'wrong packet or reused example turn')
    lookup, rows = routes.audit(doc, args.plan, args.seal)
    need(lookup['intent_digest'] == pin(card), 'participant mismatch')
    outputs = {'intent': routes.intent.artifacts(card, questions), 'lookup': routes.artifacts(lookup, rows)}
    dest.mkdir(exist_ok=False)
    for name, files in outputs.items():
        routes.emit(dest/name, files, False)
    print('Participant intent and lookup only:', pin(card), pin(lookup))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--ledger', type=Path, help='external canonical same-view ledger JSON')
    cli.add_argument('--plan', help='independent registration SHA-256')
    cli.add_argument('--seal', help='independent organizer ledger SHA-256')
    cli.add_argument('--out', type=Path, help='new external directory for participant reports')
    args = cli.parse_args()
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and __debug__, 'use python -B -I -S')
    validate_tree(ROOT)
    sys.path[:0] = [str(ROOT/'scripts'), str(SHARED/'codex-385-rua-schema-constrained'),
                    str(SHARED/'codex-383-rua-intent-worker')]
    if any(v is not None for v in vars(args).values()):
        need(all(vars(args).values()), 'pass all four participant arguments')
        participant(args)
    else:
        reports = verify_examples()
        validate_tree(ROOT)
        print_examples(*reports)


if __name__ == '__main__':
    main()
