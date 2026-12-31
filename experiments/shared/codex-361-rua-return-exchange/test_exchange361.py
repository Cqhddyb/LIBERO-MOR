"""Test the assignment diagnostic on invented pairs, never an unfinished participant."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exchange361 as x


def arm(start, wait, retry):
    names = ('neither', 'wait_only', 'retry_only', 'either')
    return dict(paths=dict(start=start,paths={'strict':names[int(wait)+2*int(retry)]}),
                outcomes=dict(wait=dict(strict=wait),retry=dict(strict=retry)))


class TestExchange(unittest.TestCase):
    def setUp(self):
        self.rows = [arm('ready', True, False), arm('wrong_bin', False, True)]

    def test_switch_orientation_lives_with_recipient(self):
        results = x.direction(['wait','retry'],self.rows,'strict')
        self.assertEqual(results, ((True,True),(False,False),'opposite','aligned'))
        self.assertEqual(x.direction(['retry','wait'],self.rows,'strict')[-1],'reversed')
        self.assertEqual(x.direction(['retry','wait'],self.rows[::-1],'strict'),results)
        self.assertEqual(x.direction(['wait','wait'],self.rows,'strict'),
                         ((True,False),(True,False),'same','same'))

    def test_unresolved_is_not_a_switch(self):
        self.rows[1]['paths']['start'] = 'unconfirmed'
        self.assertIsNone(x.direction(['wait','retry'],self.rows,'strict')[-1])

    def test_invalid_moves_with_decision_not_start(self):
        self.assertEqual(x.direction(['invalid','retry'],self.rows,'strict'),
                         ((False,True),(False,False),'invalid','invalid'))
        for pair in (['retry'],['wait','invented'],['wait','retry','retry']):
            with self.assertRaises(ValueError):
                x.direction(pair,self.rows,'strict')

    def test_zero_net_does_not_imply_invariance(self):
        self.rows[1] = arm('wrong_bin',True,False)
        a,b,_,label = x.direction(['wait','retry'],self.rows,'strict')
        self.assertIsNone(label)
        self.assertEqual(x.transition(a,b), dict(n=2,before=1,after=1,gain=1,loss=1,net=0,net_rate=0.0))

    def test_no_partial_panel_or_ambiguous_choice(self):
        with self.assertRaises(ValueError):
            x.diagnostic({}, {}, {})
        with self.assertRaises(ValueError):
            x.choice(dict(hold=True,retry=True,invalid_first=False))
        with self.assertRaises(ValueError):
            x.build(seal='0'*64)
        with self.assertRaises(ValueError):
            x.build(index=Path('missing'))

    def test_text_reference_only(self):
        result = json.loads((x.HERE/'control.json').read_bytes())
        self.assertEqual(x.pin(result), 'a63d936e487139dea2bd03918ff98eab099534f0b81cf67f38daeb5e4340087e')
        self.assertNotIn('first_decision', result)
        self.assertIsNone(result['participant_score'])
        strict = result['instruction_only']['strict']['all']
        self.assertEqual(strict['required']['same'],57)
        self.assertEqual(strict['required']['object_pairs'],10)
        self.assertEqual(strict['assigned_to_exchanged']['before'],384)


if __name__ == '__main__':
    unittest.main()
