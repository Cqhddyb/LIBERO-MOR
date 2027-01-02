"""Independent arithmetic: bit masks, all 24 assignments and the 298 exclusion list."""
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-348-atlas-repeat-paths'))
import archive348 as src
from vla_diag_atlas_outcomes import pin, read, require

NAMES = ('ap', 'ar', 'bp', 'br')
LABELS = ('requested', 'destination', 'target', 'both')


def check_rows(result, groups):
    n = len(groups)
    require((n, n*4) == (result['starts'], result['requests']), 'wrong denominators')
    table = [[0]*4 for _ in range(4)]
    failures, direct = defaultdict(Counter), Counter()
    summation = 0
    for group in groups:
        require(set(group) == set(range(4)), 'missing direction')
        wins = [[(group[i][0] >> j) & 1 for j in range(4)] for i in range(4)]
        summation += sum(sum(wins[i][j] for i, j in enumerate(order)) for order in permutations(range(4)))
        for i, (mask, pred, support, earlier) in group.items():
            for j in range(4):
                table[i][j] += wins[i][j]
                direct[LABELS[i ^ j]] += support >> j & 1
            if wins[i][i]:
                continue
            if not mask:
                tag = 'predicate_with_contact' if pred else 'no_predicate'
            elif mask.bit_count() > 1:
                tag = 'multiple_others'
            else:
                tag = LABELS[i ^ (mask.bit_length()-1)]
            failures['all'][tag] += 1
            failures['lost' if earlier else 'never'][tag] += 1
    require(result['strict_matrix'] == table and result['supported'] == direct, 'four-way totals')
    baseline = result['uniform_assignment']
    require(baseline['yes']*6 == summation and baseline['n'] == n*16 and
            baseline['rate'] == summation/(24*n*4), 'permutation mean')
    for shift, label in enumerate(LABELS):
        require(result['strict'][label] == sum(table[i][i ^ shift] for i in range(4)), label)
    require(all(Counter(result['failures'][k]) == failures[k] for k in ('all', 'lost', 'never')), 'failure bins')
    for shift in (1, 2):
        a = result['pairs'][LABELS[shift]]
        patterns = Counter()
        starts = Counter()
        both = exclusive = 0
        for group in groups:
            delta = 0
            for i in range(4):
                j = i ^ shift
                if i > j:
                    continue
                x, y = group[i][0], group[j][0]
                code = ''.join('1' if b >> c & 1 else '0' for b in (x, y) for c in (i, j))
                delta += int(code[0])+int(code[3])-int(code[1])-int(code[2])
                both += code[0] == code[3] == '1'
                exclusive += x == 1 << i and y == 1 << j
                other = 'unresolved' if '00' in (code[:2], code[2:]) else 'multiple'
                tag = {'1001':'follows', '0110':'reversed', '1010':'fixed_left', '0101':'fixed_right'}
                patterns[tag.get(code, other)] += 1
            starts['equal' if not delta else 'higher' if delta > 0 else 'lower'] += 1
        require(Counter(a['response']) == patterns and a['n'] == 2*n and a['both_pass'] == both and
                a['exclusive_all_four'] == exclusive and Counter(a['original_vs_swap_starts']) == starts,
                'different pair interpretation')
        known = 2*n - patterns['unresolved'] - patterns['multiple']
        require(a['follows_given_resolved'] == dict(yes=patterns['follows'], n=known,
                rate=patterns['follows']/known if known else None), 'conditional denominator')


def audit(card):
    plan, events = src.inputs()
    profile = read(HERE.parent/'codex-298-atlas-partner-triangle/plan.json')
    require(card['profile_roster'] == pin(profile) and card['plan'] == src.PLAN and card['events'] == src.EVENTS and
            card['order'] == list(NAMES) and card['excluded_joint'] == 674, 'source drift')
    omitted = {f"atlas-transfer-v1--{r['scene']}--s{r['layout']}" for r in profile['excluded']}
    raw = {pin(row): row for row in src.archive() if row['physical']['process']['terminal']['horizon'] == 280}
    requests = {r['request_id']: r for r in plan['requests'] if len(r['predicates']) == 1}
    require(len(raw) == 1664 and len(requests) == 820 and len(omitted) == 12, 'archive changed')
    for peer, entries in events['observations'].items():
        groups, arenas = defaultdict(dict), {}
        for event in entries:
            if event['request'] not in requests:
                continue
            r = requests[event['request']]
            row = raw.pop(event['raw'])
            physical = row['physical']
            t = physical['process']['terminal']
            # Use numeric bit intersection across ten ticks, not string matching.
            flags = [3]*4
            for tick in zip(*physical['endpoint']['window'], strict=True):
                flags = [a & int(b) for a, b in zip(flags, tick, strict=True)]
            pred = sum((f & 1) << i for i, f in enumerate(flags))
            direct = sum((f == 3) << i for i, f in enumerate(flags))
            mask = 0 if sum(t['terminal_contact_steps'].values()) else pred
            i = NAMES.index(row['goal'])
            require(event['strict'] is bool(mask >> i & 1) and row['key'] == event['key'] and
                    row['replay'] == pin(physical) == event['replay'], 'changed raw receipt')
            k = r['start_id']
            require(i not in groups[k] and arenas.setdefault(k, r['arena']) == r['arena'], 'duplicate')
            groups[k][i] = mask, pred, direct, t['strict_first'] is not None
        report = card['peers'][peer]
        require(len(groups) == 205 and set(arenas.values()) == report['surfaces'].keys(), 'start coverage')
        check_rows(report['full'], list(groups.values()))
        check_rows(report['profiles'], [g for k, g in groups.items() if k.startswith('atlas-transfer-v1--')
                                        and k not in omitted])
        for room, values in report['surfaces'].items():
            check_rows(values, [g for k, g in groups.items() if arenas[k] == room])
    require(len(raw) == 24, 'unmatched controls')


if __name__ == '__main__':
    receipt = read(HERE/'card.json')
    audit(receipt)
    print('Independent recount: two policies, six surfaces, matched subset and permutation means OK', pin(receipt))
