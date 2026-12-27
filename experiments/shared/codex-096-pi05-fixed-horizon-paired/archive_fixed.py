"""Verify the original transport archive and publish unmodified traces, redacting runtime paths."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import tarfile

from fixed_plan import digest, load, require

ARCHIVE = 'a6d8ba2c5addb0bea09f7ad422f560c08ce2396315e58a381b204dfd348ac9eb'


def publish(archive, dest):
    require(sha256(archive.read_bytes()).hexdigest() == ARCHIVE, 'unexpected original transport archive')
    plan, _ = load()
    rows = [r for r in plan['rows'] if r['status'] == 'planned']
    registry = {}
    inventory = {}
    files = {}
    with tarfile.open(archive) as src:
        for member in src:
            require(member.isfile(), 'unexpected non-file member')
            if '/runtime' not in member.name:
                continue
            runtime = json.load(src.extractfile(member))
            key = digest(runtime)
            path = runtime['backend'].pop('norm_stats_ref')
            suffix = 'pi05_libero/assets/physical-intelligence/libero/norm_stats.json'
            require(key not in registry and path.endswith('/' + suffix), 'runtime duplicate or path drift')
            runtime['backend']['norm_stats_ref'] = suffix
            registry[key] = runtime
        for row in rows:
            name = row['suite'] + '/' + row['id'] + '.json.gz'
            for source, target in [('run1', 'traces'), ('cpu3', 'replay')]:
                raw = src.extractfile(source + '/' + name).read()
                files[target + '/' + name] = raw
                inventory[target + '/' + name] = sha256(raw).hexdigest()
            trial = json.loads(gzip.decompress(files['traces/' + name]))
            require(trial['runtime_sha256'] in registry and trial['row'] == row, 'wrong receipt')
        require(len(src.getmembers()) == len(files) + len(registry), 'unexpected archive inventory')
    public = dict(archive_sha256=ARCHIVE, runtime_by_original_digest=registry, sha256=inventory,
                  redaction='backend.norm_stats_ref: absolute prefix removed; original runtime digest is the lookup key')
    files['index.json'] = json.dumps(public, indent=2, sort_keys=True).encode() + b'\n'
    dest.mkdir(parents=True, exist_ok=False)
    for name, blob in files.items():
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as f:
            f.write(blob)
    print('index sha256:', sha256(files['index.json']).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('dest', type=Path)
    args = parser.parse_args()
    publish(args.archive, args.dest)
