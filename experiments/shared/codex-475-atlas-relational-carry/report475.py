"""Recount the qualification experiment; never load model data or step an environment."""
import argparse
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit475
import carry475 as source
from carry475 import canonical, digest, need


def results(phases):
    p = source.locked()
    studies = {}
    previous = None
    for phase in phases:
        r = source.check(p, phase)
        need(canonical(r) == canonical(audit475.audit(phase, previous)), 'readers disagree')
        studies[phase] = r
        previous = digest(r)
    return studies


def report(studies):
    groups = [g for r in studies.values() for g in r['groups']]
    sent = [g for g in groups if g['matrix']]
    passed = sorted(g['index'] for g in groups if g['eligible'])
    specs = [source.group(i) for i in passed]
    jobs = [source.task.generate(i, j)[0] for i in passed for j in range(4)]
    need(len({g['index'] for g in groups}) == len(groups) == len({g['screen']['start']['reset'] for g in groups}),
         'shared handover or index')
    def aggregate(k):
        return [[sum(g[k][i][j] for g in sent) for j in range(4)] for i in range(6)]
    def bounds(k):
        values = [r[k] for g in sent for r in g['own']]
        return [min(values), max(values)] if values else None
    return dict(studies={k:digest(v) for k,v in studies.items()}, screens=len(groups)*4,
                physical=len(sent)*6, replays=len(sent)*6, ticks=len(sent)*1680,
                eligible=passed, excluded={str(g['index']):g['excluded'] or ['control'] for g in groups if not g['eligible']},
                surfaces=sorted({j['room'] for j in jobs}), requests=len({j['request'] for j in jobs}),
                graphs=len({tuple(g['graph']) for g in specs}), meanings=len({tuple(j['semantic']) for j in jobs}),
                executed_groups=len(sent), arms=source.ARMS, strict=aggregate('matrix'), tolerant=aggregate('tolerant'),
                nominal=[sum(g['nominal'][i] for g in sent) for i in range(6)],
                vertical_completed=sum(g['vertical']['strict'] for g in sent),
                own_ranges={k:bounds(k) for k in ('peak_um','forward_um','cross_um','longest_dwell')},
                own_initial_completion=sum(r['first_done'] is not None for g in sent for r in g['own']),
                own_lost_completion=sum(r['lost_after_done'] for g in sent for r in g['own']),
                policy_score=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pilot-only', action='store_true')
    cli.add_argument('--expect')
    args = cli.parse_args()
    summary = report(results(['pilot'] if args.pilot_only else ['pilot', 'rest']))
    if args.expect:
        need(args.expect == digest(summary), 'unexpected summary')
    print(canonical(summary))
    print('summary', digest(summary))
