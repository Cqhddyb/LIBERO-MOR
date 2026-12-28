"""Compare the sealed decision panels against the same measured branches."""
import argparse
from collections import Counter
from fractions import Fraction
from pathlib import Path

import exam232 as second
from exam232 import HERE, encode, need, read, save, sha
import compare200 as first
import vla_diag_rua_conditioned as routing

AGENTS = ('2b', '8b')
MENUS = first.ORDER
SMALL = '7542816cca7a3f56f40e517719605ab395f64e2821933309339c0a57e48778d1'


def contrast(out, choices):
    """The same menu and same physical state, not differences of marginal counts."""
    need(set(choices) == set(AGENTS) and all(x.keys() == out.keys() for x in choices.values()),
         'unmatched supervisor inputs')
    if any('invalid' in m.values() for m in choices.values()):
        return None
    pairs = Counter()
    outcomes = {m:Counter() for m in routing.panel.METRICS}
    for k, r in out.items():
        words = [choices[a][k] for a in AGENTS]
        need(all(w in routing.panel.RELATIVE for w in words), 'unknown choice')
        pairs[':'.join(words)] += 1
        arms = [routing.panel.resolve(r, w) for w in words]
        for m, counts in outcomes.items():
            counts[''.join(str(int(r[a][m])) for a in arms)] += 1
    changed = sum(v for k, v in pairs.items() if len(set(k.split(':'))) > 1)
    doc = dict(returns=len(out), choices=dict(pairs), different_choices=changed)
    for m, counts in outcomes.items():
        diff = counts['01'] + counts['10']
        need(diff <= changed, 'verdict changed without a different action')
        doc[m] = dict(both=counts['11'], neither=counts['00'], only_2b=counts['10'], only_8b=counts['01'],
                      different_outcomes=diff, changed_choice_only=changed-diff)
    return doc


def compare(out, maps):
    report = {}
    for menu in MENUS:
        choices = {a:{k:maps[a][menu][k] for k in out} for a in AGENTS}
        doc = dict(paired=contrast(out, choices))
        for a, words in choices.items():
            # Even a complete subset cannot rehabilitate an invalid real answer in the full menu.
            doc[a] = None if 'invalid' in maps[a][menu].values() else routing.evaluate(out, words)
        if any(doc[a] is None for a in AGENTS):
            doc['paired'] = None
        else:
            for m in routing.panel.METRICS:
                matched = doc['paired'][m]
                for a in AGENTS:
                    need(doc[a]['overall'][m]['successes'] == matched['both'] + matched['only_'+a],
                         'marginal success mismatch')
        report[menu] = doc
    return report


def check(write=False, export=None):
    answers = {'2b':second.check(), '8b':first.actions.check()}
    pins = {a:sha(encode(d)) for a,d in answers.items()}
    need(pins == {'2b':SMALL, '8b':first.ANSWERS}, 'unsealed action panel')
    maps = {a:d['actions']['decisions'] for a,d in answers.items()}
    physical = first.physical.check(export=export)
    need(sha(encode(physical)) == first.PHYSICAL and physical['full_48_score'] is None
         and not physical['pending'] and physical['excluded_returns'] == [42,43], 'unsealed outcomes')
    original = first.match(answers['8b'], physical)
    need(encode(original) == encode(read(first.HERE / 'comparison.json')), '8B projection drift')
    out = physical['paired']['by_return']
    groups = first.physical.groups()
    for a in AGENTS:
        need(set(maps[a]) == set(MENUS) and all(v.keys() == out.keys() for v in maps[a].values()),
             'different return keys')
        if export is not None:
            second.prior.api.export_choices(answers[a]['actions'], export / a)
    report = dict(schema='conditioned-supervisor-comparison-v1', decisions=pins, physical=first.PHYSICAL,
                  starts=physical['paired']['starts'], returns=len(out), original_pairs=24,
                  full_48_score=None, new_physical_runs=0, panels={})
    for group, n in [('all',46), ('matched_origin',32)]:
        subset = {k:out[k] for k in groups[group]}
        need(len(subset) == n, 'changed denominator')
        result = compare(subset, maps)
        for menu, doc in result.items():
            for metric in routing.panel.METRICS:
                prev = original['menus'][menu][group][metric]
                row = doc['8b']['overall'][metric]
                need(all(prev[k] == row[k] for k in ('successes','skill_calls','gains','losses','allocation')),
                     'different interpretation of the same 8B choice')
        report['panels'][group] = result
    if write:
        save(HERE / 'card.json', report)
    need(encode(report) == encode(read(HERE / 'card.json')), 'summary mismatch')
    return report


def display(doc):
    print('232 | same measured forks; hold / retry counts fixed within source; no new physical episodes')
    for group, menus in doc['panels'].items():
        for menu in MENUS:
            row = menus[menu]
            for a in AGENTS:
                if row[a] is None:
                    print(group, menu, a, 'no projection')
                    continue
                r = row[a]['overall']['strict']
                print(group, menu, a, 'strict', r['successes'], '/', row[a]['returns'],
                      'calls', r['skill_calls'], 'min/mean/max', r['minimum'],
                      Fraction(**r['uniform']), r['maximum'], 'gained/lost', r['gains'], r['losses'])
            if row['paired'] is not None:
                print('  changed decisions', row['paired']['different_choices'], 'changed strict',
                      row['paired']['strict']['different_outcomes'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--export', type=Path)
    args = parser.parse_args()
    doc = check(write=args.write, export=args.export)
    if args.json:
        print(encode(doc).decode())
    else:
        print(sha(encode(doc)))
        display(doc)
