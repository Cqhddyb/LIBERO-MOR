"""Validate the complete decision ledger separately from the tested continuation outcomes."""
import argparse
import gzip
import json
from pathlib import Path
import sys

import exam198 as exam
from exam198 import HERE, encode, need, read, save, sha
sys.path.insert(0,str(HERE.parent/'codex-193-rua-portable-return-panel'))
import import193 as reference
import vla_diag_rua_action_panel as api

PILOT = '97faed27cf7f2f4b3261f20be1f60d9ea32ca56d96beb96ab9108e8d7b839e30'
REST = 'a860bffb24d8ba2ca74910f2faa0d280b5938d16f8d192895deae00c46939f53'
GATE = 'e6f1130f2be0470b470d86eca4f23ae7f464cd2f74bfca67de3311c8d4421a5d'


def load():
    raw = gzip.decompress((HERE/'other_answers.json.gz').read_bytes())
    first,other = read(HERE/'first_answers.json'),json.loads(raw)
    need(encode(other)+b'\n'==raw and sha(encode(first))==PILOT and sha(encode(other))==REST,'changed replies')
    need(exam.verify('pilot',first)==exam.verify('rest',other)==GATE,'unstable policy')
    return first,other


def check(write=False,archive=None,export=None):
    a,b = load()
    rows = a['rows']+b['rows']
    calls = a['calls']+b['calls']
    packets = exam.packet_pins() if archive is None else exam.verify_packets(archive)
    manifest = reference.manifest()
    _,qs,_ = api.register(manifest)
    need(qs==exam.frozen()[1] and len(calls)==len(rows)==122,'different input set')
    doc = api.tally(manifest,rows,packets)
    report = dict(gate=GATE,pilot=PILOT,rest=REST,worker_ns=sum(c['local_ns'] for c in calls),
                  new_physical_runs=0,actions=doc)
    if write:
        save(HERE/'actions.json',report)
    need(encode(report)==encode(read(HERE/'actions.json')),'changed action card')
    if export is not None:
        api.export_choices(doc,export)
        save(export/'answers.json',rows)
        save(export/'pairs.json',manifest)
    return report


def display(doc):
    a = doc['actions']
    print('198 | conditional decisions only | questions',a['questions'],'gray',a['unique_gray'],'invalid',a['invalid'])
    print('stable',a['stable'],'switched',a['switched'],'unresolved',a['unresolved'])
    for k,m in sorted(a['by_menu'].items()):
        print(k,encode(m).decode('utf-8'))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--archive',type=Path)
    ap.add_argument('--export',type=Path)
    doc = check(**vars(ap.parse_args()))
    print(sha(encode(doc)))
    display(doc)
