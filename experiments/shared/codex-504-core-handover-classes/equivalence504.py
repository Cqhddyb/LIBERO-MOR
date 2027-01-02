"""Minimal organizer-side calculation; raw bytes must already match the admitted file inventory.

This function is also usable by an offline organizer with the original archived
shards. Only ID and handover fields are projected after file authentication.
"""
import hashlib
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_core_handovers import classes, require


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate JSON key')
    return obj


def project(raw, groups, gates, plan):
    models, ids, layouts, masks, reference = plan
    n = len(models)
    require(len(ids) == len(set(ids)) == len(layouts) == len(reference) and
            len(set(models)) == len(groups) == len(gates) == len(masks) == n, 'inventory shape')
    require(all(len(mask) == len(ids) and set(mask) <= {'0','1'} for mask in masks), 'applicability')
    names = [k for m in models for k in groups[m][0]] + list(gates)
    require(len(names) == len(set(names)) and set(names) == set(raw), 'file inventory')
    hashes = {k:hashlib.sha256(b.replace(b'\r\n', b'\n')).hexdigest() for k,b in raw.items()}
    require(all(hashes[k] == v for k,v in gates.items()), 'gate commitment')
    for files, signature in groups.values():
        blob = json.dumps({k:hashes[k] for k in files}, sort_keys=True, separators=(',',':')).encode('ascii')
        require(hashlib.sha256(blob).hexdigest() == signature, 'shard commitment')
    columns = []
    for mid, mask in zip(models, masks):
        remaining = {k for k,x in zip(ids,mask) if x == '1'}
        starts = {}
        for name in groups[mid][0]:
            for line in raw[name].splitlines():
                row = json.loads(line, object_pairs_hook=unique)
                key = row['episode_id']
                require(key in remaining, 'unregistered or duplicate entry')
                remaining.remove(key)
                value = row['handover_state_sha256']
                require(type(value) is str and re.fullmatch('[a-f0-9]{64}', value), 'missing state digest')
                starts[key] = value
        require(not remaining, 'incomplete run')
        columns.append([starts.get(k) for k in ids])
    require(all(type(v) is str for v in reference), 'missing external reference')
    return classes(layouts, columns+[reference])
