"""No new model calls. Construct an example from the old public synthetic probe, not real answers."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import card235
import gate235 as g
import independent235


def example():
    parent = g.read(g.HERE.parent/'codex-200-rua-three-way-delegation'/'first_answers.json')
    spec = g.profile()
    gate = dict(profile=spec,checks=parent['gate']['checks'])
    return dict(schema='rua-synthetic-only-8b-v1',protocol=g.PLAN,wheels=g.LOCK,
                checkpoint=spec['model'],gate=gate,questions=[])


class Parity(unittest.TestCase):
    def test_timing_does_not_identify_an_answer(self):
        doc = example()
        doc['gate']['checks'][0]['local_ns'] += 100
        self.assertEqual(g.certify(doc),g.GATE)
        for value in (-1,True,1.0):
            doc['gate']['checks'][1]['local_ns'] = value
            self.assertRaises(ValueError,g.certify,doc)

    def test_valid_word_is_not_a_matching_generation(self):
        doc = example()
        for name,x in [('response','a'*64),('tokens',1),('stage',False),('answer','CHEESE'),('extra',None)]:
            other = deepcopy(doc)
            for c in other['gate']['checks']:
                c[name] = x
            self.assertRaises(ValueError,g.certify,other)

    def test_reject_cross_model_task_and_environment(self):
        doc = example()
        for item in (dict(doc,wheels='0'*64),dict(doc,questions=['unregistered']),dict(doc,checkpoint='2b'),
                     dict(doc,gate=g.read(g.HERE/'2b-pilot.json')['gate'])):
            self.assertRaises(ValueError,g.certify,item)
        doc['gate']['checks'].pop()
        self.assertRaises(ValueError,g.certify,doc)

    def test_no_physical_projection_without_an_approved_ledger(self):
        self.assertEqual(card235.SEALED,independent235.SEALED)
        with patch.dict(card235.SEALED,{},clear=True),patch.dict(independent235.SEALED,{},clear=True):
            self.assertRaises(ValueError,card235.check,model='8b')
            self.assertRaises(ValueError,independent235.audit,'8b')
