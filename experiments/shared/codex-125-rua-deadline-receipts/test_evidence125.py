import unittest

import card125 as card


class Evidence(unittest.TestCase):
    def setUp(self):
        self.doc = card.load(card.HERE/'evidence.json')
        self.pilot = card.load(card.HERE/'pilot.json')

    def test_card(self):
        physical = card.check()['physical']
        self.assertEqual((physical['physical_ticks'],physical['replay_ticks'],physical['policy_episodes']), (94,27,0))

    def test_counted_twice(self):
        self.doc['branches'][1] = self.doc['branches'][0]
        with self.assertRaises(ValueError):
            card.verify(self.doc)

    def test_intermediate_not_only_terminal(self):
        self.doc['native']['7']['states'][3] = 'a'*64
        with self.assertRaises(ValueError):
            card.verify(self.doc)

    def test_wrong_start_on_zero(self):
        self.doc['native']['0']['states'][0] = 'b'*64
        with self.assertRaises(ValueError):
            card.verify(self.doc)

    def test_late_reauthorization(self):
        self.doc['branches'][-1]['control']['availability']['can_issue'] = True
        with self.assertRaises(ValueError):
            card.verify(self.doc)

    def test_forged_primary_and_reference(self):
        self.pilot['native']['20']['states'][-1] = 'e'*64
        self.pilot['branches'][0]['native_sha256'] = card.sha(card.encode(self.pilot['native']['20']))
        with self.assertRaises(ValueError):
            card.build(self.doc, self.pilot)


if __name__ == '__main__':
    unittest.main()
