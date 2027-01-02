"""Rebuild the fixed cohort and separate external example from their public evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
RELEASE = SHARED/'codex-079-multimodel-ten-policy-canonical-release/release'
sys.path[:0] = [str(HERE), str(SHARED/'codex-081-full-process-core-paired-matrix')]
import evidence486 as proof
from evidence486 import a, history, need, pin, decode
import external_projection as external
import paired_matrix
import vla_diag_request_transfer as v

PAIRED = 'add445e7e2fdace73a835567133e281fe84c625031fc76728b2c12e44ae21fd5'
EXTERNAL = '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af'
OUTPUT = HERE/'report.json'


def inputs():
    episodes, ledger, firsts = proof.sources()
    need(episodes == v.overlap.manifest() and a.verify(history.ARCHIVE)['core_n'] == 5255, 'native audit')
    need(a.sha(RELEASE/'ledger.json') == history.LEDGER and
         a.read(RELEASE/'ledger.json')['models'] == ledger, 'release ledger')
    plan = v.schedule(episodes)
    original = {e['pair_group_id']: e['episode_id'] for e in episodes if e['probe'] == 's0'}
    for ep, key in zip(episodes, paired_matrix.build_matrix()['rows'], strict=True):
        need(key['episode_id'] == ep['episode_id'] and original[ep['pair_group_id']] == key['paired_clean_id'],
             'wrong paired matrix')
    data = decode((HERE/'paired.json').read_bytes())
    need(pin(data) == PAIRED and set(data['models']) == set(history.MODELS), 'pair commitment')
    header = dict(version=proof.VERSION, manifest=a.MANIFEST_HASH, events=history.PROJECTION_SHA,
                  ledger=history.LEDGER, verified=5255, groups=list(plan),
                  fields=list(proof.ITEMS), entry=list(proof.VIEWS))
    need({k:x for k,x in data.items() if k != 'models'} == header, 'pair schema')
    return episodes, plan, ledger, firsts, data['models']


def restore(mid, episodes, plan, record, firsts, extra):
    card = history.card_for(mid, record)
    spec = a.contracts()['models'][mid]
    need(card == a.read(RELEASE/f'diagnostic_card_{mid}.json'), 'release card')
    allowed = {e['episode_id'] for e in a.applicable(episodes, spec)}
    events = {}
    for e, bit, row in zip(episodes, record['core'], firsts['rows'], strict=True):
        uid = e['episode_id']
        need((uid in allowed) == (bit != '-') == (row is not None), 'eligibility changed')
        if bit != '-':
            events[uid] = history.unpack(row, e, bit)[0]
    labels = {g: events[x['episode_id']]['strict'] for g, (x, _, _) in plan.items()}
    pairs = None
    if extra is not None:
        pairs = {}
        for (g, (x, y, _)), fields in zip(plan.items(), extra, strict=True):
            same, actions, end, old, left, right = fields
            need(type(actions) is type(end) is bool and left[2] is not None and right[2] is not None,
                 'incomplete native side evidence')
            def side(ep, values):
                return v.attach(events[ep['episode_id']], values, ep['max_steps'])
            pairs[g] = v.pair(side(x, left), side(y, right), same, actions, end, old)
    return v.score(plan, card, labels, pairs)


def build():
    episodes, plan, ledger, firsts, extras = inputs()
    native = {mid: restore(mid, episodes, plan, ledger[mid], firsts[mid], extras[mid]) for mid in history.MODELS}
    need([m for m in native if native[m]['status'] == 'NC'] == ['intact_zero'], 'language consumers')
    path = proof.ORIGINAL/'external_core.json'
    need(a.sha(path) == EXTERNAL, 'external evidence changed')
    card, _, rows = external.unpack(decode(path.read_bytes()))
    demo = v.from_verified(card, rows, projected=True)
    need(demo['overall']['same_actions'] is demo['overall']['same_end'] is None and
         demo['overall']['original']['infer_us'] is None, 'unexpected external metadata')
    return dict(manifest=a.MANIFEST_HASH, ledger=history.LEDGER, events=history.PROJECTION_SHA,
                paired=PAIRED, external=EXTERNAL, native=native, external_03=demo)


def show(data):
    print('Policy: A B both | A-only B-only neither | B met A only / both | both first requested / also strict | tasks >=1..5')
    for mid, result in [*data['native'].items(), ('external_03 (separate)', data['external_03'])]:
        r = result['overall']
        if r is None:
            print(mid, result['original_strict'], 'NC')
            continue
        old, joint, f = r['goals_on_b'], r['strict'], result['single_switch']
        print(mid, result['original_strict'], r['changed']['strict'], joint['both'], '|',
              joint['a_only'], joint['b_only'], joint['neither'], '|', old['a_only'], old['both'], '|',
              f['table']['requested_set']['requested_set'], f['both_requested_and_strict'], '|',
              *result['both_at_least_1_to_5'])
    print('canonical SHA-256', pin(data))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new', type=Path, help='write a new file, never overwrite the reference')
    cli.add_argument('--detail', choices=[*history.MODELS, 'external_03'])
    args = cli.parse_args()
    data = build()
    if args.new:
        buf = json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        need(sha256(buf).hexdigest() == pin(data), 'serialization drift')
        with args.new.open('xb') as out:
            out.write(buf+b'\n')
    else:
        need(pin(decode(OUTPUT.read_bytes())) == pin(data), 'report changed')
    if args.detail:
        print(v.text(data['external_03'] if args.detail == 'external_03' else data['native'][args.detail]))
    else:
        show(data)
