"""Verify the prior commitment and evidence, then score saved predictions."""
from collections import Counter
import hashlib
import json

from mask import HERE, bank, encode, read
from predict import predict


def load(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


def main():
    for name, expected in load('commitment.json').items():
        assert hashlib.sha256((HERE / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest() == expected
    truth, data, predictions = map(load, ('key.json', 'evidence.json', 'predictions.json'))
    raw = read(HERE / 'injected.csv')
    cases = bank(raw)
    assert len(set(map(tuple, truth.values()))) == len(truth) == 32
    assert truth.keys() == data.keys() == predictions.keys()
    assert all(cases[tuple(label)] == data[k] for k, label in truth.items())
    kinds = sorted({v[1] for v in truth.values()})
    summary = {'new_trials': len(raw), 'cases': len(truth), 'by_kind': {}}
    for label in kinds:
        ids = [k for k, v in truth.items() if v[1] == label]
        trials = [r for r in raw if r['kind'] == label]
        assert len(ids) == 4
        summary['by_kind'][label] = dict(
            success=sum(data[k]['success'].count('1') for k in ids),
            quartets=len(ids), edits={a: sum(int(r[a]) > 0 for r in trials) for a in ['grip_edits','z_edits']},
            patterns=dict(Counter(data[k]['first'] for k in ids)),
            probes=dict(Counter('/'.join(data[k]['rescue']) for k in ids if data[k]['rescue'])))
    for mode in ['events', 'with_probe']:
        probe = mode == 'with_probe'
        assert all(predict(data[k], probe) == v[mode] for k, v in predictions.items())
        confusion = {category: dict(Counter(predictions[k][mode] for k, v in truth.items()
                                           if v[1] == category)) for category in kinds}
        normal_fp = sum(n for c, n in confusion['normal'].items() if c not in ('normal', 'abstain'))
        abstain = sum(p[mode] == 'abstain' for p in predictions.values())
        correct = sum(p[mode] == truth[k][1] for k, p in predictions.items())
        called = len(truth) - abstain
        summary[mode] = dict(confusion=confusion, normal_false_positive=normal_fp,
                             abstain=abstain, identified=called, correct=correct,
                             coverage=called/len(truth), accuracy_if_called=correct/called if called else None)
    print(json.dumps(summary, indent=2))
    (HERE / 'summary.json').write_bytes(encode(summary))


if __name__ == '__main__':
    main()
