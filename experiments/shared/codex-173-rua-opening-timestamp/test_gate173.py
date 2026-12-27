from copy import deepcopy
import unittest

from exam173 import HERE, MODELS, session, skill

PILOT = '15d67a9d5bfed138a42a577322186cd2d0ed8fb2fcf7900706172a83b5ca4b39'


class Gate(unittest.TestCase):
    def test_first_physical_pair(self):
        doc = skill.read(HERE/'pilot.json')
        self.assertEqual(session.pilots(doc),PILOT)
        self.assertEqual([len(doc[m]['calls']) for m in MODELS],[7,7])
        for m in MODELS:
            self.assertEqual([r['question'] for r in doc[m]['calls']],session.keys('pilot'))
            for field,changed in (('packet','0'*64),('question','1'*64),('wait_ns',0),('word','A')):
                bad = deepcopy(doc[m])
                bad['rows'][0][field] = changed
                with self.assertRaises(ValueError): session.verify(m,'pilot',bad)
            with self.assertRaises(ValueError): session.verify(m,'rest',doc[m])
