from copy import deepcopy
import unittest

from transfer175 import DEV_CONTROLS, HERE, motion, read, verify_dev


class Pilot(unittest.TestCase):
    def test_paired(self):
        metrics = verify_dev()
        self.assertEqual(sum(int(r['strict']) for r in metrics),8)
        self.assertEqual(sum(int(r['tolerant']) for r in metrics),8)

    def test_evidence(self):
        doc = read(HERE/'dev_controls.json',DEV_CONTROLS)
        dec = motion.development()
        for fault in ('handover','movement','duplicate','replay','nc'):
            rows = deepcopy(doc)
            if fault=='handover': rows[0]['motion']['grants'][0]['returned']=False
            if fault=='movement': rows[0]['motion']['requested']='0'*64
            if fault=='duplicate': rows[1]=rows[0]
            if fault=='replay': rows[2]['replay']='0'*64
            if fault=='nc': rows[3]['decision']['route']='blocked'
            with self.assertRaises(ValueError):
                motion.verify_panel(dec,rows)
