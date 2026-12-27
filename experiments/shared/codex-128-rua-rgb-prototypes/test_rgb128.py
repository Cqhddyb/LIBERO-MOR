import base64
import unittest

import numpy as np
import card128 as c
import worker128 as w


def pixels(f,b):
    return base64.b64encode(bytes([f])*(256*256*3)+bytes([b])*(256*256*3)).decode()


class Prototypes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,cls.rows = c.locked(c.PLAN)

    def test_layout(self):
        for row in self.rows:
            ids = {x['index'] for x in row['examples']}
            self.assertEqual(ids,{r['index'] for r in self.rows if r['layout']!=row['layout']})
            self.assertNotIn(row['index'],ids)
            self.assertEqual(len(set(x['query'] for x in row['examples'])),len(ids))

    def test_tile_channels_and_extremes(self):
        tiles = w.tiles(pixels(255,0))
        self.assertEqual(tiles.shape,(2,16,16,3))
        self.assertTrue(np.all(tiles[0]==255*256) and not tiles[1].any())
        d = w.distances(tiles,[(k,w.tiles(pixels(0,255))) for k in w.LABELS for _ in range(2)])
        self.assertEqual(d['plate'],[768*(2*255*256)**2]*2)

    def test_no_metadata_or_self_example(self):
        packet = dict(rgb=pixels(10,20), examples=[dict(rgb=pixels(2,27),command='plate'),
                      dict(rgb=pixels(16,10),command='basket')])
        a = w.predict(packet)
        self.assertEqual(a,w.predict({**packet,'examples':packet['examples'][::-1]}))
        for bad in ({**packet,'layout':0},{**packet,'rgb':packet['examples'][0]['rgb']},
                    {**packet,'examples':[dict(x,command='plate') for x in packet['examples']]}):
            with self.assertRaises(ValueError):
                w.predict(bad)

    def test_tie_and_reversal(self):
        pair = w.predict(dict(rgb=pixels(0,0),examples=[dict(rgb=pixels(255,0),command='plate'),
                              dict(rgb=pixels(0,255),command='basket')]))
        c.validate(pair,1)
        self.assertIsNone(c.choice(pair['actual'],(0,1)))
        self.assertEqual(c.choice(pair['actual'],(0,)),'basket')
        self.assertEqual(c.choice(pair['swapped'],(0,)),'plate')
        pair['actual']['plate'][0] = -1
        with self.assertRaises(ValueError):
            c.validate(pair,1)

    def test_ledger(self):
        card = c.check()
        self.assertEqual((card['inputs'],card['new_model_calls'],card['new_episodes']),(6,0,0))
        for k in c.VIEWS:
            a,b = (card['results'][mode][k] for mode in ('actual','swapped'))
            self.assertEqual(a['invalid'],b['invalid'])
            self.assertEqual(a['receiver']['n']+b['receiver']['n']+a['invalid'],6)
            self.assertEqual(sum(v['correct']['n'] for v in a['by_layout'].values()),a['receiver']['n'])

    def test_cross_projection(self):
        for all_correct in (True,False):
            values = {i:s['landing'] if all_correct else None for i,s in enumerate(self.spec['states'])}
            r = c.evaluate(self.spec,self.rows,values)
            self.assertEqual(r['invalid'],0 if all_correct else 6)
            self.assertEqual(r['cross']['four']['pass_rate']['n'],12 if all_correct else 0)
            self.assertEqual(r['cross']['eight']['invalid_groups'],0 if all_correct else 6)


if __name__=='__main__':
    unittest.main()
