"""Recompute all four upstream evidence gates. Do not call any simulator or policy."""
from __future__ import annotations

import argparse
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
for folder in ('codex-120-atlas-evidence-coverage','codex-189-atlas-low-robot-witness',
               'codex-221-atlas-shared-receiver','codex-226-atlas-two-bin-witness'):
    sys.path.insert(0,str(HERE.parent/folder))
import coverage120 as original
import card189 as low
import card221 as shared
import card226 as sorting
from bank_audit import bank, encode, need, sha

# Canonical JSON digests; the upstream validators also check each source's receipts.
PINS = {'original':'aa6de67b91e2b5075d0ab7c0c581b97f6d2ebb717db75b7c9f1dbe09cc790b80',
        'low':'1f7f55ed146514ae24f4b827c9913895837cd5133cfffc6bc8ceb790b214750c',
        'shared':'a6213fc1d1dd89894b1e51c8a29f7ff960be5c1b9c07a49ae3de3ff1868539f7',
        'sorting':'96451c8327601a1c7f55dc444e4c805ee335a9a96539a14c1b51504c9da316b1'}


def record(index,job,receipt):
    need(receipt['replay']==sha(encode(receipt['physical'])), 'missing independent replay digest')
    return dict(index=index,scene=job['scene'],init=job.get('init',0),goal=job.get('goal','ar-br'),
                request=job['request'],bddl=job['bddl'],seed=job['seed'],semantic=job['semantic'],
                start=job['start'],trace=job['trace'],end=job['end'],witness=job['key'],replay=receipt['replay'])


def original_rows():
    doc = original.check()
    need(sha(encode(doc)) == PINS['original'], 'original panel changed')
    census = original.dual
    _,old,_,cases = census.schedule()
    all_rows = old['rows'] + original.read('dual_census')['rows']
    by_key = {r['key']:r for r in all_rows}
    need(len(by_key)==len(cases)==len(all_rows),'unregistered physical controls')
    graphs = low.read(original.HERE/'graphs.json')
    accepted = {(g['scene'],g['init']) for g in graphs if g['paired']}
    rows = []
    for idx,(j,goal) in enumerate(cases):
        if (j['scene'],j['init']) not in accepted:
            continue
        key = census.w.identity(j,goal)
        evidence = by_key[key]
        need(census.w.score(goal,evidence['physical'])['witnessed'], 'selected a failed high control')
        meta,_ = bank.SCENES[j['scene']].compile(j['init'],goal)
        job = dict(j,goal=goal,key=key,request=meta['request_id'],bddl=meta['bddl_sha256'],
                   start=meta['start_id'],seed=meta['seed'],semantic=meta['semantic_id'])
        rows.append(record(idx,job,evidence))
    need(len(rows)==2*len(accepted)==doc['dual_control']['both']['requests'],'incomplete original pairs')
    return rows


def later_rows(name,source,runner,receipts):
    doc = source.check()
    need(sha(encode(doc)) == PINS[name], 'reference card changed')
    key = {'low':'eligible_slots','shared':'accepted','sorting':'accepted_slots'}[name]
    accepted = doc['summary'][key]
    rows = []
    for idx,receipt in enumerate(receipts):
        job = runner.job(idx)
        if (idx if name=='shared' else job['slot']) not in accepted:
            continue
        need(runner.inspect(idx,receipt)['witnessed'] and receipt['ticket']['key']==job['key'],
             'unmatched physical witness')
        rows.append(record(idx,job,receipt))
    need(len(rows)==len(set(accepted))*(1 if name=='shared' else 2),'incomplete source export')
    return rows


def freeze():
    panels = dict(original=original_rows(),low=later_rows('low',low,low.r,low.load()),
                  shared=later_rows('shared',shared,shared.run,shared.evidence()),
                  sorting=later_rows('sorting',sorting,sorting.run,sorting.evidence()))
    return dict(schema='atlas-joint-sources-v1',cards=PINS,panels=panels)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    args = ap.parse_args()
    data = encode(freeze())+b'\n'
    path = HERE/'sources.json.gz'
    if args.freeze:
        with path.open('xb') as stream:
            stream.write(gzip.compress(data,mtime=0))
    need(data == gzip.decompress(path.read_bytes()),'unmatched source rows')
    print(sha(data))
