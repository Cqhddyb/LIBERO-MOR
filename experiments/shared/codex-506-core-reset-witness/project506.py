"""Offline, organizer side: compare a Gate and public controls to the *same* Core rows.

Only true/false answers may leave the archive. No scoring or cross-policy grouping.
"""
import hashlib
import json
import re


def check(ok, why):
    if not ok:
        raise ValueError(why)


def unique(items):
    value = dict(items)
    check(len(items) == len(value), 'duplicate keys')
    return value


def valid(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


def compare(raw, groups, gates, plan):
    mids, first, refs = plan
    ids = {k for _, pairs in refs for k,_ in pairs}
    check(first in ids and all(pairs and len(dict(pairs)) == len(pairs) and all(valid(v) for _,v in pairs)
                               for _,pairs in refs) and len(dict(refs)) == len(refs), 'bad references')
    check(len(set(mids)) == len(mids) == len(groups) == len(gates) and set(mids) == set(groups), 'models')
    names = [f'gate03_{m}.json' for m in mids]
    check(set(names) == set(gates), 'gates')
    names += [k for items,_ in groups.values() for k in items]
    check(len(set(names)) == len(names) and set(names) == set(raw), 'inventory')
    hashes = {k:hashlib.sha256(b.replace(b'\r\n', b'\n')).hexdigest() for k,b in raw.items()}
    check(all(hashes[k] == v for k,v in gates.items()), 'gate hash')
    for items, signature in groups.values():
        index = json.dumps({k:hashes[k] for k in items}, sort_keys=True, separators=(',',':')).encode('ascii')
        check(hashlib.sha256(index).hexdigest() == signature, 'shard commitment')
    result = []
    for m in mids:
        gate = json.loads(raw[f'gate03_{m}.json'], object_pairs_hook=unique)
        h = gate['handover_state_sha256']
        check(gate['model_id'] == m and gate['gate_passed'] is True and valid(h), 'bad gate')
        starts = {}
        for name in groups[m][0]:
            for line in raw[name].splitlines():
                row = json.loads(line, object_pairs_hook=unique)
                key = row['episode_id']
                if key in ids:
                    value = row['handover_state_sha256']
                    check(key not in starts and valid(value), 'duplicate or invalid start')
                    starts[key] = value
        check(set(starts) == ids, 'missing same-key start')
        result.append([h == starts[first], *[starts[k] == v for _,pairs in refs for k,v in pairs]])
    return result
