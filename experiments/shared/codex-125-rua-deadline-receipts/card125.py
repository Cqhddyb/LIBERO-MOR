"""Offline protocol check. There is no repeated simulation in this command."""
from __future__ import annotations

import argparse

from run125 import HERE, encode, fx, load, need, sha, verify

PILOT = 'bdbdaa4d650ef3e5946f43ddbd77ff3e1476fd97b2e895fcf5a518b4875e0cfa'
EVIDENCE = '2581f7f9a0da79854445780f474ba93c18898a05b76cb588bf609589d386c74c'


def build(doc, pilot):
    verify(pilot, pilot=True)
    totals = verify(doc)
    need(sha(encode(pilot)) == PILOT and sha(encode(doc)) == EVIDENCE, 'unexpected physical records')
    need(encode(pilot) == encode({**doc, 'branches':doc['branches'][:1], 'native':{'20':doc['native']['20']}}),
         'pilot was replaced')
    fixtures = fx.synthetic()
    need(encode(fixtures) == encode([fx.expected(w,c) for w in fx.WRITERS for c in fx.CASES]), 'fixture drift')
    uncertain = [r for r in fixtures if r['receipt']['executed'] is None]
    controls = {w:{} for w in fx.WRITERS}
    for row in doc['branches']:
        r = row['control']
        controls[r['writer']][r['case']] = dict(ticks=r['tick'], calls=r['calls'], receipt=r['receipt']['status'],
                                                 can_issue=r['availability']['can_issue'], trace=row['native_sha256'])
    need(controls['direct'] == controls['skill'], 'writers differ')
    return dict(profile=fx.VERSION, pilot=PILOT, evidence=EVIDENCE, synthetic=dict(
        cases=len(fixtures), callbacks=sum(r['calls'] for r in fixtures), confirmed=sum(r['tick'] for r in fixtures),
        unknown_final=len(uncertain), fixture_sha256=sha(encode(fixtures))), physical=dict(
        **totals, writers=list(fx.WRITERS), matched_per_writer=controls['direct'],
        prefixes={k:sha(encode(v)) for k,v in doc['native'].items()}),
        clock='controlled', clock_is_deployment_measurement=False, network_outages_measured=False)


def check(write=False):
    result = build(load(HERE/'evidence.json'), load(HERE/'pilot.json'))
    path = HERE/'card.json'
    if write:
        with path.open('xb') as out:
            out.write(encode(result)+b'\n')
    need(encode(load(path)) == encode(result), 'deadline card mismatch')
    return result


def display(card):
    data = card['physical']
    print('125 | controlled deadlines, direct = skill |', data['branches'], 'branches,',
          data['physical_ticks'], 'ticks and', data['replay_ticks'], 'independent native ticks |',
          ', '.join(f"{name}={data['matched_per_writer'][name]['ticks']}" for name in fx.PHYSICAL),
          '| no policy scores')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    display(check(parser.parse_args().write))
