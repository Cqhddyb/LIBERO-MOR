"""Joint first choices and strict completion on verified four-request groups."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import NamedTuple

from vla_diag_compare import paired
from vla_diag_stages import fraction, need

PROBES = ('s0', 'C2_rebind', 'C1_spatial', 'C1C2_swapped_B')
CELLS = ('orig_A', 'orig_B', 'swap_A', 'swap_B')
CLASSES = ('AB', 'BA', 'AA', 'BB', 'unresolved')
LAYOUTS = ('original', 'swapped')


class Quartet(NamedTuple):
    first: tuple
    strict: tuple
    anchor: tuple


def pair_kind(first):
    need(len(first) == 2 and all(x in ('A', 'B', 'other', 'none') for x in first), 'Invalid choices')
    word = ''.join(first)
    return word if word in CLASSES else 'unresolved'


def events(q):
    need(len(q.first) == len(q.strict) == 4 and all(type(v) is bool for v in q.strict), 'Four endpoints required')
    out = {}
    for name, i in zip(LAYOUTS, (0, 2)):
        correct = pair_kind(q.first[i:i+2]) == 'AB'
        strict = all(q.strict[i:i+2])
        out[name+'_first'] = correct
        out[name+'_strict'] = strict
        out[name+'_joint'] = correct and strict
    for kind in ('first', 'strict', 'joint'):
        out['four_'+kind] = out['original_'+kind] and out['swapped_'+kind]
    return out


def summarize(group):
    n = len(group)
    need(n > 0, 'No complete quartets')
    flags = [events(q) for q in group]
    result = dict(quartets=n, layouts={}, outcomes={k:fraction(sum(g[k] for g in flags), n) for k in flags[0]})
    kinds = []
    for name, i in zip(LAYOUTS, (0, 2)):
        choices = [q.first[i:i+2] for q in group]
        kinds.append([pair_kind(x) for x in choices])
        counts = Counter(kinds[-1])
        correct = sum((a == 'A') + (b == 'B') for a,b in choices)
        result['layouts'][name] = dict(classes={k:counts[k] for k in CLASSES},
            changed_ab=fraction(counts['AB'] + counts['BA'], n), requested=fraction(correct, 2*n),
            contains_none=sum('none' in x for x in choices), contains_other=sum('other' in x for x in choices))
    matrix = Counter(zip(*kinds, strict=True))
    result['original_by_swapped'] = {a:{b:matrix[a,b] for b in CLASSES} for a in CLASSES}
    need(matrix['AB','AB'] == result['outcomes']['four_first']['k'], 'Inconsistent joint count')
    return result


def by_source(data, before=None):
    if before is not None:
        need(data.keys() == before.keys() and all(before[k].anchor == v.anchor for k,v in data.items()),
             'Unmatched quartet identity or handover')
    def block(keys):
        rows = [data[k] for k in keys]
        item = summarize(rows)
        if before is not None:
            changes = [(events(before[k]), events(data[k])) for k in keys]
            item['paired'] = {name:paired((a[name], b[name]) for a,b in changes) for name in item['outcomes']}
        return item
    strata = defaultdict(list)
    for key in data:
        strata[key[0]].append(key)
    return dict(all=block(data), by_source={str(k):block(keys) for k,keys in strata.items()})


TRANSITIONS = ('00', '01', '10', '11')


def target_changes(before, after):
    """Pair each requested identity across both layouts and two matched policies."""
    need(before and before.keys() == after.keys() and all(before[k].anchor == q.anchor for k,q in after.items()),
         'Unmatched target identity or handover')
    counts = defaultdict(Counter)
    units = Counter()
    for key, old in before.items():
        new = after[key]
        for q in (old, new):
            events(q)  # Same four-cell and type checks as the single-policy binding report.
        for offset, target in enumerate('AB'):
            units[key[0]] += 1
            for metric in ('first', 'strict'):
                def bit(q, i):
                    return int(q.first[i] == target if metric == 'first' else q.strict[i])
                orig, swap = (f'{bit(old, i)}{bit(new, i)}' for i in (offset, offset+2))
                counts[key[0]][metric, orig, swap] += 1

    def block(c, size):
        output = dict(n=size)
        for metric in ('first', 'strict'):
            matrix = {a: {b: c[metric,a,b] for b in TRANSITIONS} for a in TRANSITIONS}
            need(sum(sum(row.values()) for row in matrix.values()) == size, 'Target count mismatch')
            n = sum(row['01'] for row in matrix.values())
            output[metric] = dict(original_by_swapped=matrix,
                original_given_swap_gain={a: fraction(row['01'], n) for a,row in matrix.items()})
        return output
    total = Counter()
    for c in counts.values():
        total.update(c)
    return dict(all=block(total, 2*len(before)), by_source={str(k):block(c,units[k]) for k,c in counts.items()})


def render_changes(lines, changes):
    from vla_diag_report import table
    lines += ['### Did a swapped gain coincide with losing the original request?', '',
              'Each unit is one target at one start across both layouts. Rows: original; columns: swapped. '
              'Bits denote before and after: 00 neither, 01 gained, 10 lost, 11 kept. '
              'The 10 / 01 cell is a same-request overlap, not a causal attribution.', '']
    for metric, title in [('first','Correct first grasp'), ('strict','Strict endpoint')]:
        m = changes['all'][metric]
        table(lines, [title, *TRANSITIONS, 'Of swapped gains'],
              [(a, *(m['original_by_swapped'][a][b] for b in TRANSITIONS),
                f"{value['k']}/{value['n']}" if value['n'] else 'No gains')
               for a in TRANSITIONS for value in [m['original_given_swap_gain'][a]]])


def core_groups(card, rows):
    from diagnostic_card import classify_quartet_signature
    signatures = card['spatial_language_signatures']
    entries = signatures['quartets']
    need(len(entries) == signatures['n_quartets_expected'] == signatures['n_quartets_complete'] == 25,
         'Expected 25 complete Core quartets')
    groups = defaultdict(dict)
    for r in rows:
        p = r['probe']
        if p not in PROBES:
            continue
        group = groups[r['pair_group_id']]
        need(p not in group, 'Duplicate request')
        group[p] = r
    data, counts = {}, Counter()
    for entry in entries:
        pg = entry['pair_group_id']
        key = entry['task_uid'], entry['init_index']
        need(key not in data and set(groups[pg]) == set(PROBES), 'Incomplete or duplicate quartet')
        rs = [groups[pg][p] for p in PROBES]
        a,b = entry['object_A'],entry['object_B']
        need(a and b and a != b and all((r['task_uid'], r['init_index']) == key and
             r['primary_targets'] == [target] for r,target in zip(rs,(a,b,a,b))), 'Quartet target mismatch')
        starts = tuple(r['handover_state_sha256'] for r in rs)
        need(starts[0] == starts[1] and starts[2] == starts[3], 'Unmatched layout handover')
        labels = {a:'A', b:'B', None:'none'}
        first = tuple(labels.get(r['probe_events']['first_grasp_instance'], 'other') for r in rs)
        strict = tuple(r['score']['strict'] for r in rs)
        cells = dict(zip(CELLS, first))
        sig = classify_quartet_signature(cells)
        need(cells == entry['cells'] and dict(zip(CELLS,strict)) == entry['strict_outcomes'] and
             sig == entry['signature'], 'Quartet reconstruction mismatch')
        counts[sig] += 1
        data[key] = Quartet(first, strict, (pg,a,b,starts))
    need(dict(counts) == signatures['counts'] and sorted(Counter(t for t,_ in data).values()) == [5]*5 and
         {k for k,g in groups.items() if PROBES[-1] in g} == {q.anchor[0] for q in data.values()},
         'Signature or source count mismatch')
    return data


def binding_report(card, rows, before=None):
    """The CLI verifies each bundle first. Only compare complete, matched language panels."""
    status = card['spatial_language_signatures']['status']
    need(status in ('evaluated','NC','untested'), 'Binding status')
    result = dict(schema='vla-diag-binding-v1', official=False, attribution='not_identified',
                  status=status, card_sha256=card['card_sha256'], split=card['provenance']['split'])
    if before is not None:
        prior, old = before
        need(prior['provenance']['split'] == result['split'], 'Different splits')
        need(prior['provenance']['manifest_sha256'] == card['provenance']['manifest_sha256'],
             'Different manifests')
        result.update(before_card_sha256=prior['card_sha256'],
                      before_status=prior['spatial_language_signatures']['status'])
        need(result['before_status'] == 'evaluated' == status, 'Cannot compare NC or untested quartets')
    if status != 'evaluated':
        return result
    data = core_groups(card, rows)
    baseline = core_groups(prior, old) if before is not None else None
    result.update(by_source(data, baseline))
    if baseline is not None:
        result['target_changes'] = target_changes(baseline, data)
    for key, stats in [('all', result['all']), *result['by_source'].items()]:
        legacy = card['diagnostics']['binding']
        check = (legacy if key == 'all' else legacy['by_task'][key])['all']
        need(stats['quartets'] == check['quartets'] and stats['outcomes']['four_first']['k'] ==
             check['signatures'].get('ABAB', 0) and stats['layouts']['swapped']['requested']['k'] ==
             sum(check['first_grasp']['target'].values()), 'Disagreement with original binding card')
    return result


def render(data):
    from vla_diag_report import frac, table
    lines = ['# Does the first grasp follow both requests?', '', f"Card: `{data['card_sha256']}`", '']
    if data['status'] != 'evaluated':
        return '\n'.join(lines + ['Binding: '+data['status']+'. No quartet counts.', ''])
    item = data['all']
    lines += ['AB: both correct. BA: both reversed. AA or BB: same first object. Unresolved: at least '
              'one other or no grasp. Only the request column counts individual trials.', '']
    table(lines, ['Layout','Correct / requests','AB or BA','AB','BA','AA','BB','Unresolved','Both strict',
                  'Both correct and strict'], [(name, frac(x['requested']), frac(x['changed_ab']),
                  *(x['classes'][k] for k in CLASSES), frac(item['outcomes'][name+'_strict']),
                  frac(item['outcomes'][name+'_joint'])) for name in LAYOUTS for x in [item['layouts'][name]]])
    table(lines, ['Original / swapped', *CLASSES],
          [(a, *(item['original_by_swapped'][a][b] for b in CLASSES)) for a in CLASSES])
    table(lines, ['Source','Orig. change','Orig. AB','Swap change','Swap AB','Four correct first grasps',
                  'Four strict','Both'],
          [(key, *(frac(v) for name in LAYOUTS for v in (x['layouts'][name]['changed_ab'],
                 x['outcomes'][name+'_first'])), *(frac(x['outcomes']['four_'+k]) for k in ('first','strict','joint')))
           for key,x in [('All',item), *sorted(data['by_source'].items())]])
    if 'paired' in item:
        lines += [f"Before: `{data['before_card_sha256']}`", '']
        table(lines, ['Event','Kept','Lost','Gained','Neither'],
              [(name, *(item['paired'][name][k] for k in ('both','before_only','after_only','neither')))
               for name in sorted(item['paired'])])
        render_changes(lines, data['target_changes'])
    return '\n'.join(lines + ['Behavioral observations only. Changing objects is not proof of understanding.', ''])
