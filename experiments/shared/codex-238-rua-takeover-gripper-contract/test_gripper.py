"""Transport and ledger calibration only; no physical trials."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import run238 as r
from run238 import codec as c
from vla_diag_rua_hybrid import INPUTS


def captures(units):
    wire = [a[:6]+[c.convert(a[6],units)] for a in c.probes()]
    return dict(units=units,wire=wire,backend=[a[:6]+[c.convert(a[6],units,decode=True)] for a in wire])


class Contracts(unittest.TestCase):
    def test_mixed_conventions(self):
        self.assertEqual([c.convert(x,'closure') for x in c.GRIPS],[0,.25,.5,.75,1])
        self.assertEqual([c.convert(x,'openness') for x in c.GRIPS],[1,.75,.5,.25,0])
        for u in c.UNITS:
            for v in c.UNITS:
                self.assertTrue(c.inspect(dict(schema=c.VERSION,direct=captures(u),skill=captures(v)))['passed'])

    def test_range_checks_do_not_catch_missing_inverse(self):
        data = dict(schema=c.VERSION,direct=captures('closure'),skill=captures('signed_close'))
        data['direct']['backend'] = deepcopy(data['direct']['wire'])
        result = c.inspect(data)
        self.assertFalse(result['passed'])
        self.assertEqual(len(result['disagreements']['direct']),4)
        self.assertEqual(result['disagreements']['direct'][0],dict(command=-1,wire=0,backend=0,errors=['backend']))
        self.assertEqual(result['disagreements']['skill'],[])
        data['direct']['backend'] = c.probes()
        data['direct']['wire'] = captures('openness')['wire']
        self.assertFalse(c.inspect(data)['passed'])
        data['skill']['wire'][0][0] *= -1
        self.assertEqual(c.inspect(data)['disagreements']['skill'][0]['errors'],['arm'])

    def test_malformed_probes(self):
        for x in (True,None,float('nan'),float('inf'),1.01,-.1):
            self.assertRaises(ValueError,c.convert,x,'openness',decode=True)
        self.assertRaises(ValueError,c.convert,0,'auto')
        record = dict(schema=c.VERSION,direct=captures('openness'),skill=captures('closure'))
        record['skill']['wire'].pop()
        self.assertRaises(ValueError,c.inspect,record)

    def test_motion_control(self):
        raw = np.zeros((280,7),dtype=np.float32)
        raw[240:260] = r.OPEN
        wire = np.zeros_like(raw)
        r.check_tapes(raw,wire)
        for t,k in ((239,6),(260,6),(245,1),(241,6)):
            bad = wire.copy()
            bad[t,k] = .125
            self.assertRaises(ValueError,r.check_tapes,raw,bad)
        self.assertRaises(ValueError,r.check_tapes,raw,wire.astype(np.float64))

    def test_reference_and_pairs(self):
        jobs,leaves = r.bank.reference()
        self.assertEqual(len(r.locked()[0]['trials']),40)
        self.assertRaises(ValueError,r.ticket,0)
        self.assertRaises(ValueError,r.slots,20)
        for i in range(1,80,2):
            p = r.project(jobs[i],leaves[i]['physical'])
            self.assertEqual(r.ticket(i)['original'],p['requested'])
            self.assertTrue(r.events(i,p)['strict'])
            self.assertEqual(r.events(i,p)['held_at_return'],jobs[i]['fault'])
            self.assertRaises(ValueError,r.validate,i,dict(ticket=r.ticket(i),grants=r.grants(),physical=p,replay=r.pin(p)))

    def test_real_hybrid_host_in_memory(self):
        obs = dict(zip(INPUTS[2:],[[0,0,0],[0,0,0,1],[0,0]],strict=True))
        backend = SimpleNamespace(_get_observations=lambda:obs, step=lambda u:(obs,0,False,None))
        env = SimpleNamespace(env=backend,get_sim_state=lambda:np.zeros(3))
        meter = SimpleNamespace(tick=lambda x:None,fingers=[{}]*280,finish=lambda:dict(clock=dict(full=dict(complete_calls=0))))
        a = np.zeros((280,7),dtype=np.float32)
        a[220:260,6] = -1
        j = r.bank.reference()[0][3]
        with patch.object(r.pc,'TransferRecorder',return_value=meter),patch.object(r.pc,'check_sim_healthy'),\
             patch.object(r.pc,'atom_codes',return_value=[0]*4):
            record,b = r.control_path(j,env,a)
        self.assertEqual(record['grants'],r.grants())
        self.assertEqual(record['physical']['block'],r.command_hash(r.ZERO))
        self.assertEqual(b[220:260,6].tolist(),[-1]*20+[0]*20)
        self.assertEqual(a[220:260,6].tolist(),[-1]*40)


if __name__=='__main__':
    unittest.main()
