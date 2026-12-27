import unittest
from unittest.mock import Mock,patch

import numpy as np

import gate174 as g


class Gate(unittest.TestCase):
    def worker(self):
        spec = g.adapter.INTERFACE
        client = Mock(spec=['info','spec','predict','reset'])
        client.spec = g.contract(spec)
        client.info = dict(interface=spec,file_sha256=g.sha(g.ENTRY.read_bytes()))
        client.predict.side_effect = [(np.full((10,7),k/5,np.float32),1.) for k in list(range(5))*2]
        return client

    @patch('gate174.exclusive',return_value=True)
    def test_two_pass(self,ex):
        client = self.worker()
        doc = g.profile(client,0)
        self.assertEqual((doc['physical_trials'],doc['synthetic_calls'],client.reset.call_count),(0,10,10))
        for k in ('chunk','tag','query','min'):
            rows = [r.copy() for r in doc['rows']]
            rows[-1][k] = rows[0][k]
            with self.assertRaises(ValueError):
                g.report(rows)
        for i in (2,7):
            doc['rows'][i]['chunk']=doc['rows'][0]['chunk']
        with self.assertRaises(ValueError):
            g.report(doc['rows'])

    @patch('gate174.exclusive',side_effect=[True,False])
    def test_exclusive(self,ex):
        with self.assertRaises(ValueError):
            g.profile(self.worker(),0)

    def test_backend_only_gets_visible_channels(self):
        policy = g.adapter.Policy.__new__(g.adapter.Policy)
        policy.model = Mock()
        obs = g.base.gate.inputs('base')
        policy.reset()
        policy.model.reset.assert_called_once_with(seed=60500,suite='',task_name='',instruction='')
        policy.predict(dict(obs,secret='do not forward'))
        keys = ('agentview_image','robot0_eye_in_hand_image','robot0_eef_pos','robot0_eef_quat',
                'robot0_gripper_qpos','instruction')
        args,kwargs = policy.model.predict_replan_chunk.call_args
        self.assertFalse(kwargs)
        for x,k in zip(args,keys,strict=True):
            self.assertIs(x,obs[k])
