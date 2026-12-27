"""A constant choice cannot pass an instruction pair or a four-question image set."""
import unittest
from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path

import card133 as c
from card133 import Pick, compare, score


def quartet(words=(0,0,1,1),name='both'):
    return [Pick(name+str(i),i//2,i%2,v) for i,v in enumerate(words)]


class Pickup(unittest.TestCase):
    def test_constant(self):
        d = score([quartet((1,1,1,1))])
        self.assertEqual([d[k]['rate'] for k in ('single','both_targets','all_four')],[.5,0,0])
        self.assertEqual(d['target_pairs'],{'constant_1':2})

    def test_destination_shortcut(self):
        d = score([quartet((0,1,0,1))])
        self.assertEqual(d['changed_with_destination_if_legal']['rate'],1)
        self.assertEqual(d['both_targets']['n'],0)

    def test_repeated_gray(self):
        d = score([quartet()]*4)
        self.assertEqual((d['distinct_inputs'],d['unique_image_sets'],d['all_four']['n']),(4,1,1))
        a,b = quartet(name='A'),quartet(name='B')
        gray = quartet(name='X')
        result = compare(zip(a+b,gray+gray,strict=True))
        self.assertEqual((result['pairs'],result['unique_ablated']),(8,4))

    def test_invalid(self):
        d = score([quartet((0,None,1,None))])
        self.assertEqual(d['invalid'],2)
        self.assertIsNone(d['changed_with_destination_if_legal']['rate'])
        self.assertEqual(d['both_targets']['rate'],.5)
        self.assertEqual(d['all_four']['rate'],0)

    def test_tamper(self):
        with self.assertRaises(ValueError):
            score([quartet(),quartet((1,1,1,1))])
        with self.assertRaises(ValueError):
            score([quartet()[:-1]])
        with self.assertRaises(ValueError):
            score([quartet(), [replace(quartet()[0],question='other'),*quartet()[1:]]])
        with self.assertRaises(ValueError):
            compare([(quartet()[0],quartet(name='X')[1])])

    def test_locked_and_no_partial(self):
        doc,_ = c.e.locked()
        self.assertEqual(c.sha(c.encode(doc)+b'\n'),c.ROSTER)
        with self.assertRaisesRegex(ValueError,'partial'):
            c.summary(dict(version=c.e.VERSION,roster=c.ROSTER,records=[],gates={}))
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'00.pending').touch()
            with self.assertRaisesRegex(ValueError,'unsettled'):
                c.e.load(p,doc)


class Evidence(unittest.TestCase):
    def test_distinct_not_design_count(self):
        card = c.check()
        self.assertEqual((card['cells'],card['unique'],card['fresh_calls'],card['new_episodes']), (80,64,54,0))
        self.assertEqual(card['transfer']['tracks']['gray']['distinct_inputs'],4)
        self.assertEqual(card['transfer']['tracks']['both']['target_pairs']['constant_1'],5)

    def test_cannot_swap_new_replies(self):
        data = c.skill.read(c.HERE/'answers.json')
        records = data['records']
        records[5]['call'],records[6]['call'] = records[6]['call'],records[5]['call']
        with self.assertRaises(ValueError):
            c.summary(data)


if __name__=='__main__':
    unittest.main()
