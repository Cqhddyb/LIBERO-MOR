"""Two fixed Core requests: wording, source goals and stage evidence. No simulation."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
ROOT = HERE.parents[2]
LIB = ROOT/'libero/libero'
CORE = S/'vla-diag-four-suite-core-probes'
PREV = S/'codex-486-core-request-transfer'
sys.path[:0] = [str(PREV), str(S/'gemini-001')]
import audit486
from audit486 import check, read
from audit_confounds import load_pruned_init_stdlib, parse_bddl_sections, parse_typed_declarations

OVEN = 'l10_02_mug_microwave_close'
PLATES = 'l10_07_two_mugs_left_right_plates'
A, B = 's0', 'C2_rebind'
WHITE, YELLOW = 'porcelain_mug_1', 'white_yellow_mug_1'
OV, REGION = 'microwave_1', 'microwave_1_heating_region'
LEFT, RIGHT = 'plate_1', 'plate_2'
NAMES = {WHITE:'white mug', YELLOW:'yellow and white mug'}
SOURCES = {
    OVEN: ('456d145f92be049f445fc77673dc583d9d17ea7afe92f6ffcb2fd1fa5565d420',
           '6b75c8d4d1e1c40b5d99c78ceea380d99ccffb0a484a4cb2d3153488a0afbbe2', 47),
    PLATES: ('0c6749b920bff1e1efe47ffb0e0b801a3e6959a650e710f376dd2b812c74e865',
             'b6f20784b381c75d715f4fdaadda1fb460cbe24adcbad76f381a009419b8474e', 84),
}
FILES = {
    'envs/predicates/base_predicates.py':'319137e95330dbb22a266a8dceb8110f18413c2bf17461550222228c4bc310a1',
    'envs/object_states/base_object_states.py':'ca6f53123336b6487bdb4feb02534ddb3a0627a4b847fe89da4460520ef01366',
    'envs/objects/site_object.py':'4907bf2550945c395b85fd92725763ada4da533ad50966eb179e637dabeeebf6',
    'envs/objects/articulated_objects.py':'f5187b0381d69a2a8736c1dcb646e5fa7c138a42950f92e30c21c2efaed52faa',
    'envs/problems/libero_kitchen_tabletop_manipulation.py':'7b8b2cd98ac778620c497251d99fe63cfecfeaafd31eb8adcf9d9e86eb23860e',
    'envs/problems/libero_living_room_tabletop_manipulation.py':'f1feac4c0f2f75f5d29a304d56e0c553824d3c5591d9ee0a65d19cf98cdf175f',
    'assets/articulated_objects/microwave.xml':'d06c1e44acb830c529a843e566deedfc5693a6e11f68a3d1d59d49021890fbdf',
    'assets/turbosquid_objects/porcelain_mug/porcelain_mug.xml':'cd72828fc40d20ccd8d3fb08ae37fbc87cb9957309eb4e3d04244554491f753e',
    'assets/turbosquid_objects/white_yellow_mug/white_yellow_mug.xml':'134bfdb2e605b60609b63c4bae60d833ad027902973dfb6b912768e0870b435e',
    'assets/turbosquid_objects/red_coffee_mug/red_coffee_mug.xml':'53ea9985fcbcb6ead587056a801e795967ac2bd5329ceedc2aed006467dc5f80',
    'assets/stable_scanned_objects/plate/plate.xml':'72b4de23b2daa3169843b784998c0c3c30a6559c6c85917c6b86e3d39fa241e6',
}
EVENTS = ('touch','bilateral','goal','ever','followed','strict20','held','held_with_contact',
          'relaxed','strict','old_on_b')


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(buf):
    return sha256(buf).hexdigest()


def pinned(path, key, *, binary=False):
    data = path.read_bytes()
    if not binary:
        data = data.replace(b'\r\n', b'\n')
    check(digest(data) == key, path.name)
    return data


def static_files():
    for name, key in FILES.items():
        pinned(LIB/name, key)
    pinned(CORE/'auditable_verifier.py', 'bf74ef7dafe32dc881df4cafc397df5d81f44d941c64d2a8df08b971af0c10bc')


def source(task, eps):
    text_sha, init_sha, width = SOURCES[task]
    rows = {(e['probe'], e['init_index']):e for e in eps if e['task_uid'] == task and e['probe'] in (A,B)}
    check(len(rows) == 10 and all(e['suite'] == 'libero_10' and e['max_steps'] == 520 for e in rows.values()), 'scope')
    name = rows[A,0]['task_name']
    check(name in ('KITCHEN_SCENE6_put_the_yellow_and_white_mug_in_the_microwave_and_close_it',
                   'LIVING_ROOM_SCENE5_put_the_white_mug_on_the_left_plate_and_put_the_yellow_and_white_mug_on_the_right_plate'),
          'unrecognized task')
    bddl = LIB/'bddl_files/libero_10'/(name+'.bddl')
    text = pinned(bddl, text_sha).decode()
    blob = pinned(LIB/'init_files/libero_10'/(name+'.pruned_init'), init_sha, binary=True)
    shape, init, bad = load_pruned_init_stdlib(blob)
    check(shape == (50, width) and not bad and len({tuple(x) for x in init[:5]}) == 5, 'starts')
    match(task, rows, parse_bddl_sections(text))
    return bddl, rows, init[:5]


def match(task, rows, sections):
    objects = parse_typed_declarations(sections[':objects'])
    check(objects[WHITE] == 'porcelain_mug' and objects[YELLOW] == 'white_yellow_mug', 'mug identity')
    if task == OVEN:
        check(['Open',OV] in sections[':init'] and parse_typed_declarations(sections[':fixtures'])[OV] == 'microwave',
              'wrong microwave')
    else:
        for plate, side in [(LEFT,'left'),(RIGHT,'right')]:
            check(['On', plate, 'living_room_table_plate_'+side+'_region'] in sections[':init'], 'plate mismatch')
    conjunction, = sections[':goal']
    check(conjunction[0].lower() == 'and' and [[w.lower() for w in item] for item in conjunction[1:]] ==
          rows[A,0]['goal_predicates'] and ' '.join(sections[':language']) == rows[A,0]['instruction'], 'BDDL drift')
    for slot in range(5):
        x,y = rows[A,slot],rows[B,slot]
        check(y['shortcut_goal_predicates'] == x['goal_predicates'] and
              all(x[k] == y[k] for k in ('seed','task_uid','task_name','init_index','pair_group_id')), 'pair drift')
        for e in (x,y):
            if task == OVEN:
                mug = YELLOW if e is x else WHITE
                goal = [['in', mug, REGION], ['close', OV]]
                prompt = f'put the {NAMES[mug]} in the microwave and close it'
                targets, receivers = [mug], [OV]
            else:
                a,b = (WHITE,YELLOW) if e is x else (YELLOW,WHITE)
                goal = [['on',a,LEFT], ['on',b,RIGHT]]
                prompt = f'put the {NAMES[a]} on the left plate and put the {NAMES[b]} on the right plate'
                targets, receivers = [a,b], [LEFT,RIGHT]
            check((e['instruction'], e['goal_predicates'], e['primary_targets'], e['allowed_receivers']) ==
                  (prompt, goal, targets, receivers), 'request drift')


def bits(e, data, bit, extra):
    touch, bilateral, goal, streak, _, _, held, contact, after = data
    check((after is not None) == (streak is not None and streak+20 <= e['max_steps']), 'follow-up')
    check(bit in '01' and (bit == '1') == (held and not contact), 'score')
    relaxed = old = None
    if extra is not None:
        relaxed = extra[4 if e['probe']==A else 5][0]
        old = extra[3] if e['probe']==B else None
    return [touch is not None, bilateral is not None, goal is not None, streak is not None, after is not None,
            after is True, held, held and contact, relaxed, bit=='1', old]


def line(rows):
    out = {}
    for label, col in zip(EVENTS, zip(*rows, strict=True), strict=True):
        check(len(col)==5 and (all(v is None for v in col) or all(type(v) is bool for v in col)), 'partial coverage')
        out[label] = None if col[0] is None else ''.join(str(int(v)) for v in col)
    return out


def build():
    static_files()
    eps, ledger, firsts, pairs, _ = audit486.raw_inputs()
    prior = read(PREV/'report.json')
    check(digest(encode(prior)) == '71b2e76fe26d39d89f0cda472be761773ac385e7f5839a017001f760e5edfbc1', '486 report')
    audit486.audit(prior)
    witness = read(CORE/'feasibility_audit_summary.json','12dfc45699ebba92aa8688536a9688c70d799805bcb2eeaf10e8846b5b162259')
    calib = read(S/'vla-diag-known-fault-calibration/cpu_contact_first_grasp_spotcheck.json',
                 'b75b4986cd08d7b1bd44c64459329d56ae49761c787a33ded860498ed57432ff')
    by_uid = {e['episode_id']:i for i,e in enumerate(eps)}
    report = {}
    for task in SOURCES:
        _, rows, _ = source(task,eps)
        mids = {}
        for mid, rec in ledger.items():
            out = {}
            proof = pairs['models'][mid]
            for probe in (A,B):
                flags = []
                for k in range(5):
                    e = rows[probe,k]
                    i = by_uid[e['episode_id']]
                    data, bit = firsts[mid]['rows'][i], rec['core'][i]
                    if proof is None and probe==B:
                        check(data is None and bit=='-', 'NC score')
                        continue
                    side = None if proof is None else proof[pairs['groups'].index(e['pair_group_id'])]
                    flags.append(bits(e, data, bit, side))
                out[probe] = line(flags) if flags else None
                if proof is not None:
                    key = 'mug_then_close' if task==OVEN else 'two_mug_assignment'
                    cell = prior['native'][mid]['strata'][key]
                    side = cell['original' if probe==A else 'changed']
                    for field in ('strict', 'followed', 'strict20', 'relaxed'):
                        check(out[probe][field].count('1') == side[field], '486 mismatch')
                    if probe==B:
                        check(out[probe]['old_on_b'].count('1') == cell['goals_on_b']['a_only']+cell['goals_on_b']['both'], 'old')
            mids[mid] = out
        def total(probe):
            applicable = [r[probe] for r in mids.values() if r[B] is not None]
            check(len(applicable)==9, 'bad denominator')
            return {k: None if applicable[0][k] is None else sum(r[k].count('1') for r in applicable) for k in EVENTS}
        keys = {rows[B,i]['episode_id'] for i in range(5)}
        found = [x for x in witness['witness_and_cpu_replay_samples'] if x['episode_id'] in keys]
        checks = [x for x in calib['samples'] if x['episode_id'] in keys]
        check(all(x['cpu_replay_passed'] and x['terminal_state_exact'] and 'strict' not in x for x in checks), 'calibration')
        report[task] = dict(models=mids, consumer_totals={A:total(A), B:total(B)},
                            reference_b=dict(samples=len(found), strict=sum(x['strict'] for x in found),
                                             replay_only_spotchecks=len(checks)))
    return dict(schema='long-request-controls-v1', sources=SOURCES, physical_runs=0, tasks=report)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new', type=Path)
    args = cli.parse_args()
    data = build()
    if args.new:
        with args.new.open('xb') as f:
            f.write(encode(data)+b'\n')
    else:
        check(encode(read(HERE/'history.json')) == encode(data), 'history changed')
    for task, result in data['tasks'].items():
        print(task, result['consumer_totals'], result['reference_b'])
    print(digest(encode(data)))
