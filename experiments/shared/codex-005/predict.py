"""Precommitted decision rule. Its only input is the anonymous evidence file."""
import json
from pathlib import Path
import sys


def predict(r, probe):
    order = r['first']
    success = r['success']
    if order == 'ABAB':
        if success == '1111' and r['carry'] == r['lift'] == '1111':
            return 'normal'
        if success == r['carry'] == '0000' and r['lift'] == '1111':
            return 'loss_after_lift'
    if r['carry'] == r['lift'] == '1111':
        match = {('AAAA', '1010'): 'fixed_A', ('AABB', '1001'): 'fixed_slot',
                 ('ABBA', '1100'): 'original_slot'}
        return match.get((order, success), 'abstain')
    if probe and order == '----' and success == r['carry'] == r['lift'] == '0000':
        rescue = tuple(r['rescue'])
        return {('1111', '0000', '1111'): 'open', ('0000', '1111', '1111'): 'height',
                ('0000', '0000', '1111'): 'both'}.get(rescue, 'abstain')
    return 'abstain'


if __name__ == '__main__':
    records = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    assert len(records) == 32
    result = {}
    for k, r in records.items():
        assert set(r) == {'first', 'success', 'lift', 'carry', 'rescue'}
        observed = {a: b for a, b in r.items() if a != 'rescue'}
        result[k] = {'events': predict(observed, False), 'with_probe': predict(r, True)}
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
