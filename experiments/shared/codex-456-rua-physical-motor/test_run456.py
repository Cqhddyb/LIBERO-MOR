"""No worker, GPU, real store or simulation: use fabricated keys or in-memory plans only."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run456 as r


class Keys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _,cls.plan = r.locked()

    def test_same_actor_namespace(self):
        expected = r.p.motor.design()
        for t,key in zip(range(0,280,8),expected['keys'],strict=True):
            payload = r.wire.fixed.packet(t)[0]
            header,rgb = payload.split(b'\n',1)
            # Native 446 uses the standard worker JSON spelling, not compact sorted JSON.
            packet = json.dumps(json.loads(header),allow_nan=False).encode()+b'\n'+rgb
            self.assertEqual(r.key_for(self.plan,{},t,r.wire.w.TEST,packet),key)

    def test_resets_not_global_and_not_reusable(self):
        jobs = self.plan['jobs']
        self.assertEqual(len({r.key_for(self.plan,j,None,'',r.run.RESET) for j in jobs}),4)
        self.assertRaises(ValueError,r.key_for,self.plan,jobs[0],None,'',b'')

    def test_already_spent_here_and_before(self):
        with TemporaryDirectory() as tmp:
            root,old = (Path(tmp).resolve()/k for k in ('new','old'))
            root.mkdir()
            old.mkdir()
            a,b = r.digest('test-only'),r.digest('unknown-only')
            (old/a).mkdir()
            self.assertRaises(ValueError,r.reserve_model,root,old,a,{})
            r.reserve_model(root,old,b,dict(model='test'))
            self.assertEqual(r.read(root/b/'spent'),dict(model='test'))
            self.assertRaises(ValueError,r.reserve_model,root,old,b,{})
            (root/'STOP').touch()
            self.assertRaises(ValueError,r.reserve_model,root,old,r.digest('other'),{})

    def test_refuse_alternate_without_matching_reference(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            token = dict(commands='0'*64,attested='a'*64)
            r.save(root/'replay.spent',token)
            r.save(root/'routes.json',dict(routes=dict(alternate=dict(applied=token['commands']))))
            (root/'alternate.bin').write_bytes(bytes(7840))
            self.assertRaisesRegex(ValueError,'sink drift',r.replay_alternating,root,None,None,token)


if __name__=='__main__':
    unittest.main()
