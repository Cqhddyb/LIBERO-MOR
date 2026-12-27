from copy import deepcopy
import unittest

import union173 as joint
import vla_diag_rua_sensor_audit as cli


class External(unittest.TestCase):
    def test_seen_once(self):
        spec,texts = joint.frozen()
        keys = joint.session().keys('all')
        self.assertEqual(len(keys),240)
        self.assertEqual(set(keys),set(texts))
        self.assertEqual(set(texts),set(spec['inputs']))
        a,b = [s.frozen()[0] for s in (joint.age,joint.panel)]
        self.assertEqual(set(a['inputs'])&set(b['inputs']),set(b['reused']))
        for k,row in spec['inputs'].items():
            self.assertEqual(k,joint.tree.question_id(texts[k],row['rgb']))
        with self.assertRaises(ValueError): joint.session().keys('rest')

    def test_explicit_control_does_not_use_time_or_rgb(self):
        doc = cli.control()
        self.assertEqual([doc[k] for k in ('distinct','references','shared','new_physical_episodes')],[240,400,60,0])
        for split,n in (('dev',4),('transfer',16)):
            b = doc['timestamps'][split]
            for arm in joint.panel.ARMS:
                data = b['arms'][arm]
                self.assertEqual(data['appropriate_both']['n'],n if arm.endswith('240') or arm=='current' else 0)
                for side in ('normal','blocked'):
                    self.assertEqual(data[side]['strict']['n'],n)
            for tick in (220,240):
                delta = b['comparisons'][f'unknown_{tick}_to_tagged_{tick}']
                self.assertEqual((delta['gained'],delta['lost']),(0,0))
            for arm in ('current','old_opening'):
                for key,value in b['arms'][arm].items():
                    self.assertEqual(value,doc['age'][split]['arms'][arm][key])

    def test_reject_partial_and_mismatched_transcripts(self):
        s = joint.session()
        words = dict.fromkeys(s.keys('all'),'RETRACT')
        complete = dict(version=joint.VERSION,roster=s.pin,answers=words)
        self.assertEqual(joint.cli.score(complete,s)['distinct'],240)
        for fault in ('missing','illegal','wrong_panel','wrong_pin'):
            doc = deepcopy(complete)
            if fault=='missing': doc['answers'].popitem()
            if fault=='illegal': doc['answers'][next(iter(words))]='DONE'
            if fault=='wrong_panel': doc['version']=joint.age.VERSION
            if fault=='wrong_pin': doc['roster']=joint.PIN
            with self.assertRaises(ValueError): joint.cli.score(doc,s)
