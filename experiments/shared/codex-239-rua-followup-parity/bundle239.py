"""Rebuild compact public receipts from the archived panels; do not ship actions, pixels or machines."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile

import panels239 as p
from panels239 import f, HERE, need
from verify239 import EXAMPLES, recount

SOURCES = {'codec':'46d638a42b4fda9ebf92009d7ecc675d6d2479ab3d1bb40a49965d668874f717',
           'learned':'81cd1ef7ebb5befb4828685ce5ca68aee5aadfdd907044362a6cfb5121e1cc5b'}


def dump(obj):
    return (json.dumps(obj,allow_nan=False,sort_keys=True,indent=2)+'\n').encode()


def text(path):
    return path.read_bytes().replace(b'\r\n',b'\n')


def examples():
    for name,source in [('codec',p.codec),('learned',p.learned)]:
        verified = f.read(HERE/(name+'.json'))
        need(f.digest(verified)==SOURCES[name],'changed archived panel')
        profiles,records = source()
        groups = verified['groups'] if name=='codec' else {'learned':verified['common_panel']}
        for case,expected in groups.items():
            selected = records if name=='learned' else [r for r in records if r[0]==case]
            plan,receipts,report = p.project(profiles,selected)
            need(len(selected)==EXAMPLES[case] and f.digest(report)==f.digest(expected),'source mismatch')
            yield case,plan,receipts,report


def build(write=False):
    files = {'vla_diag_rua_followup.py':text(Path(f.__file__)), 'verify239.py':text(HERE/'verify239.py'),
             'README.md':text(HERE/'portable.md')}
    results = {}
    for case,plan,receipts,expected in examples():
        pin = expected['plan']
        extended = f.audit(plan,pin,receipts,after_pass=True)
        common,cells = recount(plan,receipts)
        need(extended==dict(expected,terminal_given_both_passed=cells) and common==expected['common_followed'],
             'endpoint mismatch')
        results[case] = dict(plan=pin,common_followed=common,terminal_given_both_passed=cells)
        for name,data in [('plan',plan),('receipts',receipts),('expected',expected)]:
            files[f'{case}/{name}.json'] = dump(data)
    need(set(results)==set(EXAMPLES),'wrong groups')
    path = HERE/'endpoint_after_pass.json'
    if write:
        p.publish(path,results)
    need(f.digest(results)==f.digest(f.read(path)),'changed endpoint summary')
    files[path.name] = dump(results)
    files['checksums.json'] = dump({k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as archive:
        for key,bytes_ in sorted(files.items()):
            info = zipfile.ZipInfo(key)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            archive.writestr(info,bytes_)
    return buffer.getvalue()


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path,help='new ZIP filename, never overwritten')
    ap.add_argument('--write',action='store_true',help='publish the additional summary once, not needed to rebuild')
    args = ap.parse_args()
    payload = build(args.write)
    with args.archive.open('xb') as stream:
        stream.write(payload)
    print('ZIP SHA256',hashlib.sha256(payload).hexdigest(),len(payload),'bytes')
