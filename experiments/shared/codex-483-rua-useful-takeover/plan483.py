"""Frozen timing support on existing carry states. No simulator or policy calls."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-476-rua-carry-compensation'
sys.path[:0] = [str(HERE), str(PREV), str(HERE.parents[2]/'scripts')]
import compensate476 as base
from compensate476 import ROOT, read, digest, need, canonical, valid, source, sha, save
import vla_diag_rua_partial_patch as budget

ORIGINAL = 'cbce4ab05baf16f81e822e9a70e6f60256d6dcc168b600f6f1901062efabdb25'
EVIDENCE = '9c14a56cbb5d540d66050413e43e9bbcce56abc1cd3546acf2560235fbd9223b'
DELAYS = (1, 4, 7)
VERSION = 'carry-remaining-authority-v1'


def original():
    old, groups = read(PREV/'plan.json'), base.original()
    doc = base.parent.ref.read(PREV/'physical.json.gz')
    need(digest(old) == ORIGINAL and base.support(old, groups, doc) == EVIDENCE, '476 support drift')
    return old, groups, doc


def history(doc):
    """Exclude even unexecuted content reservations and all previous carry paths."""
    seen = {u['motion']['commands'] for u in doc['units']}
    cross = HERE.parent/'codex-478-rua-crossed-carry'
    for phase, evidence, receipt in [
            ('pilot', '1ca476c98e4f5b6c35fd5bcbd60afdb7bb6a23fb7973fac889b9ea7b49923547',
             '94da5bb6cdf76190f24b15cad30e30248e2331d16a2f6373e45866c831dcd9eb'),
            ('rest', 'be8e9764fe0c5fafaf42f81af1167e4bee6fe7d567d2b4ae3d1872f5bd681213',
             '650bddd9d211cf5f831c7b0f9e90d9c029d14b842d201c84f84ed5a04a26294a')]:
        controls = base.parent.ref.read(base.OLD/(phase+'.json.gz'))
        proof = read(cross/(phase+'.proof.json'))
        need(digest(controls) == evidence and digest(proof) == receipt, 'changed controls')
        seen.update(u['motion']['commands'] for g in controls['groups'] for u in g['units'])
        for route, seal in proof['seals'].items():
            record = base.parent.ref.read(cross/f'{phase}.{route}.json.gz')
            need(digest(record) == seal, 'changed crossed carry')
            seen.update(u['trace']['commands'] for u in record['units'])
    reserved = read(HERE.parent/'codex-480-rua-loaded-carry-fidelity/release.json')
    need(digest(reserved) == '144201104029eacce473560585d15fca1f3c911303cc8cec9be4189a2364e6da', 'reservation drift')
    seen.update(row[role]['commands'] for row in reserved['rows'] for role in ('full', 'endpoint'))
    return seen


def setup(old, doc):
    files = (Path(__file__), HERE/'physical483.py', Path(budget.__file__), PREV/'compensate476.py')
    sources = {**old['sources'], **{p.relative_to(ROOT).as_posix(): source(p) for p in files}}
    return dict(version=VERSION, original=ORIGINAL, evidence=EVIDENCE, lags=list(DELAYS),
                sources=sources, host=old['host'], views=old['views'], history=digest(sorted(history(doc))))


def job(pair, j, proof):
    return dict(pair=pair, key=digest([j['start'], proof['delivered']]), proof=proof,
                **{k: j[k] for k in ('index', 'role', 'lost', 'request', 'bddl', 'start')})


def verify(plan, old, doc):
    need(digest(old) == ORIGINAL and digest(doc) == EVIDENCE and
         canonical(plan) == canonical(dict(setup(old, doc), jobs=plan['jobs'])), 'registry drift')
    gone = history(doc)
    for n, (entry, delay) in enumerate(zip(plan['jobs'], DELAYS*32, strict=True)):
        pair = n//len(DELAYS)
        left, right = old['jobs'][pair*2:pair*2+2]
        a, b = left['proof'], right['proof']
        out = entry['proof']['delivered']
        proof = dict(fallback=a['delivered'], proposal=b['delivered'], delivered=out,
                     lag=delay, first=146+delay, remaining=8-delay, changed=list(range(146+delay, 154)),
                     prefix=a['prefix'], nonplanar=a['nonplanar'], receipt_checked=False)
        need(valid(out) and out not in gone and canonical(entry) == canonical(job(pair, left, proof)),
             'repeated content or altered intervention')
        gone.add(out)
    need(len(set(base.keys(plan))) == 289, 'identity count')


def match(j, u, data):
    old, groups, doc = data
    base.check_unit(j, u, groups[j['index']]['screens'][0])
    offset = 2*j['pair']
    for anchor in doc['units'][offset:offset+2]:
        base.pair_check(anchor, u)
    stop = j['proof']['first']
    need(doc['units'][offset]['motion']['signals'][:stop] == u['motion']['signals'][:stop],
         'physical change before delivery')


def verify_table(plan, table, data):
    verify(plan, data[0], data[2])
    need(set(table) == {'plan', 'units'} and table['plan'] == digest(plan), 'wrong physical support')
    for j, u in zip(plan['jobs'], table['units'], strict=True):
        match(j, u, data)
    return digest(table)
