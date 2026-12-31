"""Component evidence must not change sensor reads, proposals, grants, or the old verdict."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import example333 as fixture
import packet_channels333 as c
from packet_channels333 import pin, oc


class Parts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = fixture.registration()
        cls.records = []
        with TemporaryDirectory() as plain, TemporaryDirectory() as observed:
            original = fixture.example(plain)
            for arm,expected in zip(oc.order(0),original['arms'],strict=True):
                world = fixture.Display()
                upper,skill = [],[]
                _,wire = oc.execute(observed,cls.reg,arm,fixture.TEXT,world.observe(),world.step,
                                    c.instrument(fixture.upper,upper),c.instrument(fixture.skill,skill),
                                    clock=fixture.LogicalClock())
                cls.records.append((wire,upper,skill,c.bind(cls.reg,wire,upper,skill),expected,world.pictures))

    def test_each_subset_of_channels(self):
        a = oc.observe('move ✓',fixture.Display().observe())
        change = lambda data: bytes([data[0]^1])+data[1:]
        b = oc.Packet('different',*(change(buf) for buf in a[1:]))
        for flags in product((False,True),repeat=4):
            other = oc.Packet(*(b[i] if f else a[i] for i,f in enumerate(flags)))
            diff = c.changed(a.digest(),other.digest(),c.parts(a),c.parts(other))
            self.assertEqual(diff,[k for k,f in zip(c.FIELDS,flags,strict=True) if f])
        self.assertIsNone(c.changed(a.digest(),b.digest()))
        self.assertIsNone(c.changed(a.digest(),b.digest(),c.parts(a)))
        with self.assertRaises(ValueError): c.changed(a.digest(),b.digest(),c.parts(b))
        with self.assertRaises(ValueError): c.parts(a._replace(state=a.state[:-1]))

    def test_same_wire_and_camera_count(self):
        for wire,upper,skill,record,expected,pictures in self.records:
            self.assertEqual((len(upper),len(skill),pictures),(28,28,28))
            self.assertEqual(oc.encode(wire),oc.encode(expected))
            self.assertEqual(c.validate(self.reg,wire,record,pin(record)),[v['parts'] for v in upper])

    def test_bad_part_or_log(self):
        wire,upper,skill,record,_,_ = self.records[0]
        for failure in ('length','order','tick','text','field','extra'):
            bad = deepcopy(skill)
            if failure=='length': bad.pop()
            if failure=='order': bad.reverse()
            if failure=='tick': bad[0]['tick'] = False
            if failure=='text': bad[0]['instruction'] = pin('wrong')
            if failure=='field': bad[0]['parts']['front'] = pin('wrong')
            if failure=='extra': bad[0]['parts']['privileged'] = pin('wrong')
            with self.subTest(failure=failure),self.assertRaises(ValueError):
                c.bind(self.reg,wire,deepcopy(bad),bad)
        with self.assertRaises(ValueError): c.bind(self.reg,wire,upper,upper)
        with self.assertRaises(ValueError): c.bind(self.reg,wire,upper,skill[:-1])
        with self.assertRaises(ValueError): c.validate(self.reg,wire,None,pin(record))
        with self.assertRaises(ValueError): c.validate(self.reg,wire,record,pin('untrusted'))
        for wrong in (dict(record,wire=pin('other')),dict(record,observations=record['observations'][1:])):
            with self.assertRaises(ValueError): c.validate(self.reg,wire,wrong,pin(wrong))

    def test_localize_and_stop_at_command_divergence(self):
        x,_,_,lhs,_,_ = self.records[2]
        y,_,_,rhs,_,_ = deepcopy(self.records[3])
        for i in (1,2):
            rec = rhs['observations'][i]
            rec['wrist'] = pin('new wrist')
            y['rows'][i]['packet'] = pin([rec[k] for k in c.FIELDS])
        rhs['wire'] = pin(y)
        raw = c.prefix(self.reg,x,y)
        self.assertEqual(raw['unlocalized'],1)
        self.assertEqual(raw['issues'],[dict(tick=10,channels=None)])
        obs = c.prefix(self.reg,x,y,before=lhs,after=rhs,before_seal=pin(lhs),after_seal=pin(rhs))
        self.assertEqual(obs,dict(compared=2,issues=[dict(tick=10,channels=['wrist'])],unlocalized=0,score=None))
        with self.assertRaises(ValueError): oc._contrast(x['rows'],y['rows'])

    def test_public_archive_does_not_claim_channel_attribution(self):
        import check_hold_channels333 as check
        r = check.public()
        self.assertIsNone(r['score'])
        for n in (1,2):
            self.assertEqual(r['by_dose'][str(n)],dict(trials=16,packets=448,scheduled=16*n,
                unchanged=448-16*n,unlocalized=16*n))
