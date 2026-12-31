"""Synthetic no-fallback checks and independent selection from the frozen reset tables."""
from itertools import combinations
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import screen349 as s


def fake(accept):
    return [dict(index=i,surface=room,layout=layout,companion=c,
                 sides={w:dict(exclude=[] if i in accept else ['excluded']) for w in s.BANKS})
            for i,(room,layout,c) in enumerate(s.KEYS)]


class Eligibility(unittest.TestCase):
    def test_incomplete_pair(self):
        data = fake([0,8,20])
        self.assertEqual(s.select(data)['selected'],[0,8,20])
        data[8]['sides']['2']['exclude'] = ['off_slot']
        self.assertEqual(s.select(data)['selected'],[])

    def test_layout_and_surface_are_required(self):
        for pool in ([0,1,2,6],[0,8,16],[0,20],[]):
            self.assertEqual(s.select(fake(pool))['feasible_triples'],0)

    def test_tie_break(self):
        self.assertEqual(s.select(fake(range(24)))['selected'],[0,9,22])
        self.assertEqual(s.select(fake([0,1,4,8,16]))['selected'],[4,8,16])

    def test_no_reordering(self):
        rows = fake([0,8,20])
        with self.assertRaises(ValueError):
            s.select(rows[:-1])
        with self.assertRaises(ValueError):
            s.select(rows[::-1])
        rows[10]['sides'].pop('1')
        with self.assertRaises(ValueError):
            s.select(rows)

    def test_frozen_gates(self):
        self.assertEqual(s.controls()['training_checks'],4)
        self.assertEqual(s.controls()['seen_visual_frames'],{'1':2,'2':4})
        self.assertEqual(len({r['source'] for bank in s.gate.banks().values() for r in bank.values()}),4)
        self.assertTrue(set(s.SURFACES).isdisjoint({'living'}))

    def test_recount(self):
        stored = s.read(s.HERE/'transfer-screen.json')
        self.assertEqual(s.encode(stored),s.encode(s.build()))
        self.assertFalse(stored['simulation_issued'])
        self.assertIsNone(stored['participant_score'])
        history = s.geometry.sources()
        allowed = history['sightlines']['summary']['screened_indices']
        resets = {x['start_id']:x['branches'] for x in history['reset']['rows']+history['census']['new_pairs']}
        cells = []
        for i, pair in enumerate(stored['candidates']):
            self.assertEqual((pair['surface'],pair['layout'],pair['companion']),s.KEYS[i])
            sides = pair['sides']
            for who, r in sides.items():
                scene = s.atlas.SCENES[r['scene']]
                self.assertEqual(scene.a,s.atlas.TARGETS[int(who)])
                self.assertEqual(scene.b,s.atlas.TARGETS[pair['companion']])
                self.assertEqual(scene.arena,pair['surface'])
                meta, _ = scene.compile(pair['layout'],'ap')
                self.assertEqual(meta['request_id'],r['request'])
                self.assertEqual(meta['bddl_sha256'],r['bddl'])
                branches = resets[meta['start_id']]
                ok = pair['layout'] in allowed[scene.id] and s.encode(branches[0])==s.encode(branches[1])
                self.assertEqual(ok,not r['exclude'])
            if all(not e['exclude'] for e in sides.values()):
                cells.append(i)
        choices = []
        for trial in combinations(cells,3):
            rooms,layouts,companions = map(set,zip(*(s.KEYS[i] for i in trial)))
            if len(rooms)>1 and len(layouts)>1:
                choices.append((len(rooms),len(companions),tuple(-i for i in trial)))
        self.assertEqual(stored['valid_pairs'],len(cells))
        self.assertEqual(stored['feasible_triples'],len(choices))
        self.assertEqual(stored['selected'],[-i for i in max(choices)[2]] if choices else [])


if __name__=='__main__':
    unittest.main()
