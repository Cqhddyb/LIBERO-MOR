import unittest
from fixture_census import inputs,program,report


class FixtureCensusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old,cls.new = inputs()
        cls.errors = [dict(request_id=s.compile(program(s))[0]['request_id'],exception='NoMeasurement') for s in cls.new]

    def test_pilot_preserved(self):
        r = report(self.old,self.new,self.errors)
        self.assertEqual((r['summary']['eligible'],r['summary']['exceptions']),(10,468))
        self.assertEqual(set(r['eligible_ids']) | (set(self.old) & set(r['failures'])),set(self.old))
        self.assertEqual(len(r['failures']),470)

    def test_reject_substitutions(self):
        for rows in (self.errors[:-1],self.errors[::-1],[dict(self.errors[0],extra=True)]+self.errors[1:]):
            with self.assertRaises(ValueError): report(self.old,self.new,rows)
        with self.assertRaises(ValueError): report(self.old,[self.new[1]]+self.new[1:],self.errors)
