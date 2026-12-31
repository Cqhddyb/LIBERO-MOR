"""Re-project ten native policies and, separately, a verified external adapter example."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
EXTERNAL = SHARED / 'codex-030-benchmark-execution'
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(SHARED/'codex-342-pace-displacement'), str(EXTERNAL)]
import vla_diag_core_overlap as v
from vla_diag_core_overlap import need
import recount342 as old
import external_projection as external

EXT_SHA = '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af'


def build():
    episodes = v.manifest()
    matrix = old.paired_matrix.build_matrix()['rows']
    need(len(episodes) == len(matrix) == 560, 'manifest length')
    rows = {e['episode_id']: e for e in episodes}
    for ep, key in zip(episodes, matrix, strict=True):
        reference = rows[key['paired_clean_id']]
        need(key['episode_id'] == ep['episode_id'] and reference['probe'] == 's0' and
             all(ep[k] == reference[k] for k in ('seed','pair_group_id','task_uid','init_index','suite')),
             'different reference')
    source = old.bound(old.TEN/'ledger.json', old.LEDGER)
    need(source == old.bound(old.RELEASE/'ledger.json', old.LEDGER), 'different release')
    need(old.native.verify(old.TEN)['core_n'] == 5255, 'historical audit')
    specs = old.native.contracts()['models']
    policies = {}
    for mid in (*old.native.BASE, *old.native.SHARDS):
        record = source['models'][mid]
        original = old.load(old.RELEASE/f'diagnostic_card_{mid}.json')
        need(original['model_id'] == mid and record['card_sha256'] == original['card_sha256'] ==
             v.core.canonical_json_sha256({k:x for k,x in original.items() if k != 'card_sha256'}), 'card')
        bits = record['core']
        need(len(bits)==560 and set(bits) <= set('01-'), 'bad strict vector')
        eligible = [(ep['episode_id'], b=='1') for ep,b in zip(episodes,bits,strict=True) if b != '-']
        projection = v.analyze(eligible, specs[mid], record['card_sha256'])
        need(projection['clean'] == old.breadth(bits,matrix)['strict'], 'clean total')
        policies[mid] = projection
    need(sum(item['applicable'] for item in policies.values()) == 5255, 'NC handling')
    raw = (EXTERNAL/'external_core.json').read_bytes()
    need(sha256(raw).hexdigest() == EXT_SHA, 'external file drift')
    card, _, restored = external.unpack(json.loads(raw))
    separate = v.from_verified(card, restored)
    need(separate['applicable'] == 560 and not separate['nc'], 'adapter coverage')
    return dict(source_native=old.LEDGER, source_external=EXT_SHA, native=policies, external_03=separate)


def show(data):
    for name in v.PANELS:
        print(name, 'marginals | common [range] / slots | tasks each, same, all five | disjoint tasks')
        for mid, card in [*data['native'].items(), ('external_03', data['external_03'])]:
            item = card['panels'][name]
            if item['status'] != 'evaluated':
                print(mid, item['status'], item['nc'])
                continue
            s = item['summary']
            print(mid, *s['marginal_strict'], '|', s['joint_strict'], (s['lower'], s['upper']), '/', s['slots'],
                  '|', s['each_condition_somewhere'], s['joint_at_least_1_to_5'][0], s['joint_at_least_1_to_5'][4],
                  '|', ','.join(s['no_common_slot_despite_each_passing']))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new', type=Path, help='export a fresh file instead of checking the published card')
    args = cli.parse_args()
    data = build()
    if args.new:
        with args.new.open('xb') as f:
            f.write(old.encode(data)+b'\n')
    else:
        need(old.encode(old.load(HERE/'cards.json')) == old.encode(data), 'example changed')
    show(data)
    print('canonical', old.pin(data))
