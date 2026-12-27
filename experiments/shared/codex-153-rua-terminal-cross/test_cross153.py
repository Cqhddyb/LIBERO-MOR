from copy import deepcopy
import unittest

import exam153 as x
import example153
import vla_diag_rua_terminal as t


class Cross(unittest.TestCase):
    def test_majority(self):
        card = t.score(t.constant('FAILED'))
        out = card['transfer']['rgb']
        self.assertEqual(out['all_questions']['correct_declaration'],t.fraction(208,256))
        self.assertEqual(out['all_questions']['balanced_accuracy'],.5)
        self.assertEqual(out['four_correct_on_positive'],t.fraction(0,48))
        self.assertEqual(out['four_correct_on_negative'],t.fraction(16,16))
        self.assertEqual(card['transfer']['gained'],0)
        self.assertEqual(card['transfer']['lost'],0)
        self.assertEqual(card['new_physical_trials'],0)
        for group in ('same_text','same_image'):
            for axis in t.AXES:
                self.assertEqual(out[group][axis]['flipped']['both_correct'],t.fraction(0,48))

    def test_oracle_is_not_a_worker(self):
        spec = t.roster()
        doc = t.constant('FAILED')
        for row in spec['rows']:
            for goal,question in row['questions'].items():
                if row['truth'][goal]:
                    doc['answers'][question] = 'DONE'
        out = t.score(doc)['transfer']
        self.assertEqual(out['gained'],48)
        self.assertEqual(out['lost'],0)
        self.assertEqual(out['rgb']['all_questions']['balanced_accuracy'],1.)
        self.assertEqual(out['rgb']['four_correct_on_positive'],t.fraction(48,48))
        for group in ('same_text','same_image'):
            for axis in t.AXES:
                self.assertEqual(out['rgb'][group][axis]['flipped']['both_correct'],t.fraction(48,48))

    def test_invalid_never_means_correct_negative(self):
        out = t.score(t.constant('INVALID'))['transfer']['rgb']
        self.assertEqual(out['four_correct_on_negative'],t.fraction(0,16))
        self.assertEqual(out['all_questions']['balanced_accuracy'],0.)
        self.assertEqual(out['all_questions']['invalid_negative'],208)
        self.assertIsNone(out['all_questions']['false_done_among_done']['rate'])
        for label in ('2b','8b'):
            doc = x.skill.read(x.f.HERE/f'pilot-{label}.json')
            x.verify(label,'pilot',doc)
            altered = deepcopy(doc)
            altered['calls'][0]['stage'] = 2
            self.assertRaises(ValueError,x.verify,label,'pilot',altered)
            self.assertRaises(ValueError,x.verify,label,'rest',doc)

    def test_fail_closed(self):
        doc = t.constant('DONE')
        self.assertRaises(ValueError,t.score,dict(doc,roster='other'))
        self.assertRaises(ValueError,t.score,dict(doc,hidden='other'))
        k = next(iter(doc['answers']))
        doc['answers'][k] = 'RETRY'
        self.assertRaises(ValueError,t.score,doc)
        doc['answers'].pop(k)
        self.assertRaises(ValueError,t.score,doc)
        self.assertRaises(ValueError,t.panel,t.roster()['rows'][1:],t.constant('DONE')['answers'])

    def test_example(self):
        spec = t.roster()
        for key in spec['gray'].values():
            msg = t.f.packet(spec,key,{})
            self.assertEqual(example153.respond(msg),dict(question=key,answer='FAILED'))


if __name__=='__main__':
    unittest.main()
