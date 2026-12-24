"""Can a strict endpoint distinguish routing decisions on the fixed two-skill development grid?"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import NamedTuple

from vla_diag_route import DUAL, TOOLS, audit, canonical, card, fraction, grid, require, sha

KINDS = ('neither', 'other_only', 'requested_only', 'both')


class Decision(NamedTuple):
    gold: str | None
    answer: str
    fallback: str
    # Both executions scored against the SAME requested destination, not their own skill names.
    strict: dict[str, bool]

    def outcome(self):
        require(self.gold in TOOLS and self.answer in (*TOOLS, 'REJECT') and self.fallback in TOOLS,
                'Unknown decision')
        require(self.strict.keys() == set(TOOLS) and all(type(v) is bool for v in self.strict.values()),
                'Two observed strict bits required')
        executed = self.fallback if self.answer == 'REJECT' else self.answer
        other = next(t for t in TOOLS if t != self.gold)
        return KINDS[2*int(self.strict[self.gold]) + int(self.strict[other])], self.strict[executed]


def summarize(groups, width):
    """Count full groups; a group with missing truth is unscored, a rejected reply is not."""
    require(width in (1, 2, 4), 'Unexpected group size')
    cells, counts = Counter(), Counter()
    for group in groups:
        require(len(group) == width, 'Partial group')
        if any(x.gold is None for x in group):
            continue
        kinds, endpoints = zip(*(x.outcome() for x in group))
        cells.update(kinds)
        unique = all(k == 'requested_only' for k in kinds)
        correct = all(x.answer == x.gold for x in group)
        flags = dict(scored=True, rejected=any(x.answer == 'REJECT' for x in group),
                     possible=all(k != 'neither' for k in kinds),
                     requested_succeeds=all(k in ('requested_only', 'both') for k in kinds),
                     discriminating=unique, answers_correct=correct, lookup_strict=all(endpoints),
                     joint=correct and all(endpoints), correct_if_discriminating=unique and correct)
        counts.update(name for name, hit in flags.items() if hit)
        if width == 2:
            counts['changed'] += {x.answer for x in group} == set(TOOLS)
    n = counts['scored']
    require(sum(cells.values()) == n*width, 'Incomplete cell counts')
    metrics = ['possible', 'requested_succeeds', 'discriminating', 'answers_correct', 'lookup_strict', 'joint']
    if width == 2:
        metrics.append('changed')
    return dict(width=width, candidates=len(groups), scored=n, unscored=len(groups)-n,
                groups_with_rejection=counts['rejected'], cells={k:cells[k] for k in KINDS},
                correct_if_discriminating=fraction(counts['correct_if_discriminating'], counts['discriminating']),
                **{k:fraction(counts[k], n) for k in metrics})


def report(doc):
    original = card(doc)  # Gate the complete grid, input hashes, CPU receipts, skill and fallback first.
    primary = {'spatial': [], 'grip': []}
    pairs = {k: [] for k in original['paired_queries']}
    blocks = {'spatial': [], 'grip_changed': [], 'grip_stable': []}
    by_start, evidence = defaultdict(dict), {}
    for key, site in grid().items():
        pair = doc['pairs'][key]
        branches = {pair[r]['skill']:pair[r] for r in ('online', 'opposite')}
        evidence[key] = {t:b['scores'] for t,b in branches.items()}
        lookup = {(c['q'],c['mirror']):c['answer'] for c in pair['calls'] if not c['gray']}

        def decision(q, mirror=False):
            goal = audit.truth(pair['online']['spot'], q, mirror)
            bits = {t:b['scores'][goal]['strict'] for t,b in branches.items()} if goal else {}
            return Decision(goal, lookup[q,mirror], site['base'], bits)

        spatial = site['case'] == 'spatial'
        primary['spatial' if spatial else 'grip'].append([decision(site['primary'])])
        if spatial:
            normal, mirror = [[decision(q, m) for q in ('left', 'right')] for m in (False, True)]
            pairs['swap_left_right'].extend([normal, mirror])
            pairs['mirror_external'].extend(zip(normal, mirror, strict=True))
            blocks['spatial'].append(normal + mirror)
        else:
            rules = [decision(q) for q in ('hold_plate', 'hold_stove')]
            pairs['reverse_grip_rule'].append(rules)
            by_start[site['ep']['pair_group_id']][site['case']] = rules
    for start in by_start.values():
        clean, slip = start['clean'], start['slip']
        changed = clean[0].gold != slip[0].gold
        blocks['grip_changed' if changed else 'grip_stable'].append(clean + slip)
        if changed:
            pairs['grip_truth_changed'].extend(zip(clean, slip, strict=True))

    panels = {name:{k:summarize(v, width) for k,v in groups.items()} for name,groups,width in
              [('primary',primary,1), ('pairs',pairs,2), ('quartets',blocks,4)]}
    for family, item in panels['primary'].items():
        prior = original['online'][family]
        require(item['lookup_strict'] == prior['strict'] and item['answers_correct'] == prior['correct'] and
                item['cells']['neither'] == prior['both_fail'], 'Primary outcome drift')
    for name, item in panels['pairs'].items():
        prior = original['paired_queries'][name]
        require(item['changed'] == prior['changed'] and item['answers_correct'] == prior['both_correct'] and
                item['groups_with_rejection'] == prior['rejected'], 'Paired decision drift')
    return dict(schema='vla-diag-routing-opportunities-v1', official=False, formal_n=0, new_episodes=0,
                branch_lookup=True, revision=original['revision'], ledger_sha256=original['ledger_sha256'],
                scores_by_skill_sha256=sha(canonical(evidence).encode()), **panels)


def compare(left, right):
    a, b = report(left), report(right)
    require(left['track'] == right['track'] == DUAL and a['revision'] != b['revision'], 'Unmatched routers')
    require(a['scores_by_skill_sha256'] == b['scores_by_skill_sha256'], 'Executed skill scores changed')
    for panel in ('primary', 'pairs', 'quartets'):
        for name, x in a[panel].items():
            y = b[panel][name]
            require(all(x[k] == y[k] for k in ('width', 'candidates', 'scored', 'cells', 'possible',
                                               'requested_succeeds', 'discriminating')), 'Opportunity drift')
    return [a, b]


def markdown(reports):
    def frac(x):
        return f"{x['k']}/{x['n']}" if x['n'] else 'No opportunity'

    lines = ['# Can the recorded branches distinguish tool choices?', '',
             'Development only. Rows overlap. Only primary answers controlled a rollout. All other '
             'endpoints are lookups, not new trials. Each column requires every request in the group.', '']
    for data in reports:
        lines += [f"## Router `{data['revision']}`", '',
                  '| Group | Scored | Any skill | Requested skill | Only requested | Answers correct | Strict | Both | Correct on discriminating groups |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        for key in ('primary', 'pairs', 'quartets'):
            for name, row in sorted(data[key].items()):
                values = [frac(row[k]) for k in ('possible', 'requested_succeeds', 'discriminating',
                          'answers_correct', 'lookup_strict', 'joint', 'correct_if_discriminating')]
                lines.append(f"| {key}: {name} | {row['scored']}/{row['candidates']} | " + ' | '.join(values) + ' |')
        lines.append('')
    return '\n'.join(lines)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ledger', type=Path)
    p.add_argument('--compare', type=Path)
    p.add_argument('--markdown', action='store_true')
    args = p.parse_args()
    doc = audit.read(args.ledger)
    reports = compare(doc, audit.read(args.compare)) if args.compare else [report(doc)]
    print(markdown(reports) if args.markdown else json.dumps(reports, indent=2, sort_keys=True, allow_nan=False))
