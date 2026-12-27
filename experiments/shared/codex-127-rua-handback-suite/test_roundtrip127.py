import json
import unittest

from audit127 import HERE, api, check, encode, sha


class RoundTrip(unittest.TestCase):
    def test_prior_calls_and_control(self):
        doc = check()
        self.assertEqual(doc['reference']['new_model_calls'],0)
        self.assertEqual(doc['reference']['reused_decisions'],136)
        control = json.loads((HERE/'roundtrip.json').read_bytes())
        self.assertEqual(control['questions_sha256'],'7fa04c2f20c40d23477d64ad4f5209714297f76642158c676ecc2b7424cd6ca1')
        self.assertEqual(sha(encode(doc['first'])+b'\n'),control['card_sha256'])
        q = api.Roster()
        lines = [encode(dict(question=k,answer='A'))+b'\n' for k in q.entries]
        self.assertEqual(sha(b''.join(lines)),control['answers_sha256'])
        self.assertEqual(control['answers'],len(lines))
        self.assertEqual(control['questions'],len(lines))


if __name__=='__main__':
    unittest.main()
