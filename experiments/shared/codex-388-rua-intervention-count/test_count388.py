"""Check exact joint counts independently, including neutral choices and grouped coverage."""
from collections import Counter
from itertools import combinations, product
from pathlib import Path
import csv
import json
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_rua_intervention_count as v


class CountTest(unittest.TestCase):
    def test_exhaustive_mixed_cells(self):
        groups = [[(False, True, True, True), (True, False, False, True)],
                  [(True, True, True, False), (False, False, False, False)],
                  [(False, True, False, True), (True, True, False, True)]]
        flat = sum(groups, [])
        for truth in product((False, True), repeat=len(flat)):
            rows = [(x[0], x[1], b, x[3]) for x, b in zip(flat, truth)]
            observed, grid = v.analyze([rows[k:k+2] for k in range(0, 6, 2)])
            fixed, local = Counter(), Counter()
            e = sum(b and r[3] for b, r in zip(truth, rows))
            for k in range(7):
                hist = Counter()
                for chosen in combinations(range(6), k):
                    y = [row[int(i in chosen)] for i, row in enumerate(rows)]
                    point = sum(y), sum(y[t] and y[t+1] for t in (0, 2, 4))
                    hist[point] += 1
                    if k != sum(truth):
                        continue
                    if sum(rows[i][3] for i in chosen) == e:
                        fixed[point] += 1
                    if all(sum(truth[t:t+2]) == int(t in chosen)+int(t+1 in chosen) for t in (0, 2, 4)):
                        local[point] += 1
                self.assertEqual(grid[k], hist)
            for name, counts in [('fixed_count_and_changed', fixed), ('fixed_per_reset', local)]:
                self.assertEqual(observed[name]['histogram'], [[*p, n] for p, n in sorted(counts.items())])

    def test_single_and_degenerate(self):
        for b, a, selected in product((False, True), repeat=3):
            doc, hist = v.analyze([[(b, a, selected, True)]])
            self.assertEqual(doc['actual']['strict'], int(a if selected else b))
            self.assertEqual(doc['gap']['placement'], 0)
            self.assertEqual(len(hist), 2)
        neutral = [[(True, True, False, False)]*6]*8
        card, _ = v.analyze(neutral)
        self.assertTrue(all(r['whole']['low'] == r['whole']['high'] == 8 for r in card['curve']))

    def test_reject_unknown_and_unchanged_drift(self):
        for bad in ([], [[]], [[(0, True, True, True)]], [[(True, None, False, True)]],
                    [[(False, True, False, False)]], [[(True, True, True, True)]*7]):
            with self.assertRaises(ValueError):
                v.analyze(bad)
        with self.assertRaises(ValueError):
            v.route_groups([])
        with self.assertRaises(ValueError):
            v.route_groups([dict(index=0, role=0, event='sham', tool=None)])

    def test_decline_reused_example_and_wrong_identity(self):
        example = v.read(v.routes.LEDGER)
        with self.assertRaises(ValueError):
            v.participant(example, v.routes.PLAN, v.routes.SEAL)
        with self.assertRaises(ValueError):
            v.participant(example, '1'*64, '2'*64)
        example['plan']['policy'] = '1'*64
        with self.assertRaises(ValueError):
            v.participant(example, v.pin(example['plan']), v.pin(example))

    def test_actual_join_and_fixed_counts_from_public_tables(self):
        rep = json.loads((HERE/'report/card.json').read_bytes())['panels']
        with (HERE.parent/'codex-377-rua-delegation-counterfactual'/'requests.csv').open(newline='') as f:
            hybrid = list(csv.DictReader(f))
        granted = [r for r in hybrid if r['source'] == 'observed']
        self.assertEqual((len(granted), sum(r['hybrid'] == 'True' for r in hybrid)), (11, 19))
        # Independent: preserve the number of grants in each dual-intent reset.
        options = []
        for i in range(16):
            pair = [r for r in hybrid if int(r['index']) == i]
            k = sum(r['source'] == 'observed' for r in pair)
            options.append([sum(pair[j]['always' if j in picks else 'direct'] == 'True' for j in range(2))
                            for picks in combinations(range(2), k)])
        freq = Counter((sum(vs), vs.count(2)) for vs in product(*options))
        self.assertEqual([[*p, n] for p, n in sorted(freq.items())], rep['hybrid_prefix']['fixed_per_reset']['histogram'])
        with (HERE.parent/'codex-386-rua-route-consequences'/'report'/'requests.csv').open(newline='') as f:
            rows = list(csv.DictReader(f))
        for a in ('visual', 'sensor'):
            matched = [r for r in rows if r['scope'] == 'matched' and r['access'] == a]
            kept = sum(r['tool'] == 'keep' for r in matched)
            self.assertEqual(kept, 2)
            freq = Counter()
            for keep in combinations(range(48), kept):
                won = Counter(r['reset'] for j, r in enumerate(matched) if r['keep' if j in keep else 'redirect'] == 'True')
                freq[sum(won.values()), sum(k == 6 for k in won.values())] += 1
            self.assertEqual([[*p, n] for p, n in sorted(freq.items())], rep['lookup_'+a]['fixed_count']['histogram'])


if __name__ == '__main__':
    unittest.main()
