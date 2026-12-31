"""No real images and no model. Adversarial control strategies for the public scorer."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import selector393 as s
from selector393 import sdk,task,camera


class Pairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gaps = {i:r['start']['gaps_um'] for i,r in enumerate(camera.panel())}
        cls.answers = {task.generate(i,j)[0]['request']:('near' if g>0 else 'far')
                       for i,gaps in cls.gaps.items() for j,g in enumerate(gaps)}

    def test_oracle(self):
        card,events = sdk.score(self.gaps,self.answers)
        self.assertEqual(card['overall'],dict(n=64,correct=64,near=32,first_listed=32))
        for p in ('language_pairs','depth_and_menu','depth_and_side'):
            self.assertEqual(card[p]['both_correct'],32)
        self.assertTrue(all(r['all_each'] for r in card['coverage'].values()))
        self.assertEqual(len(events),64)

    def test_inverted(self):
        card,_ = sdk.score(self.gaps,{k:'near' if v=='far' else 'far' for k,v in self.answers.items()})
        self.assertEqual(card['language_pairs']['both_wrong'],32)
        self.assertEqual(card['overall']['correct'],0)

    def test_constant(self):
        card,_ = sdk.score(self.gaps,dict.fromkeys(self.answers,'far'))
        self.assertEqual(card['overall']['correct'],32)
        self.assertEqual(card['language_pairs']['always_far'],32)
        self.assertEqual(sum(r['any_each'] for r in card['coverage'].values()),4)
        self.assertFalse(any(r['all_each'] for r in card['coverage'].values()))

    def test_menu(self):
        answers = {task.generate(i,j)[0]['request']:sdk.menu(i)[0] for i in self.gaps for j in (0,1)}
        card,_ = sdk.score(self.gaps,answers)
        self.assertEqual(card['overall']['first_listed'],64)
        self.assertEqual(card['language_pairs']['both_correct'],0)
        self.assertEqual(card['depth_and_side']['both_correct'],0)
        self.assertEqual(card['depth_and_menu']['both_correct'],16)

    def test_reject(self):
        b = dict(self.answers)
        k = next(iter(b))
        for x in (True,'Near',None,'near '):
            self.assertRaises(ValueError,sdk.score,self.gaps,dict(b,**{k:x}))
        self.assertRaises(ValueError,sdk.score,self.gaps,dict(b,unexpected='far'))
        bad = dict(self.gaps)
        bad[0] = bad[0][::-1]
        self.assertRaises(ValueError,sdk.score,bad,b)
        del b[k]
        self.assertRaises(ValueError,sdk.score,self.gaps,b)

    def test_matched(self):
        for i in self.gaps:
            q = [sdk.prompt(i,j).replace(task.generate(i,j)[0]['instruction'],'<user>') for j in (0,1)]
            self.assertEqual(q[0],q[1])
            self.assertEqual(len(s.wire.header(q[0],camera.reference(i)['images']).splitlines()),1)
            self.assertEqual(sdk.menu(i),sdk.menu(i^3))
            self.assertNotEqual(sdk.menu(i),sdk.menu(i^1))
            self.assertEqual(sdk.resolve(self.gaps[i],'near'),i%2)
        self.assertEqual(s.stats(range(1,21))['p95_ns'],19)

    def test_ledger(self):
        fixture = s.read(s.HERE/'gate.json')
        records = []
        for q in s.roster('pilot'):
            mock = fixture['checks'][0]
            turn = dict(header=q['header'],packet=s.pin(q),ns=1,wait_ns=3,length=45,generated=len(mock['generated']),
                        value='near',output_tokens=s.pin(mock['generated']),input_tokens=s.pin(0),
                        response=s.sha(mock['text'].encode()))
            records.append(dict(key=q['key'],turn=turn))
        card,_ = s.recount(records,['pilot'])
        self.assertEqual(card['card']['language_pairs']['always_near'],2)
        self.assertRaises(ValueError,s.recount,records[:-1],['pilot'])
        self.assertRaises(ValueError,s.recount,records[::-1],['pilot'])
        records[0]['turn']['packet'] = records[1]['turn']['packet']
        self.assertRaises(ValueError,s.recount,records,['pilot'])


if __name__=='__main__':
    unittest.main()
