from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run426 as r
from run426 import d


def fixture():
    job = dict(key='1'*64,commands='2'*64,condition='clean',side=0,pair='test',wait='worker',ticks=120)
    start = dict(code='400',axis='reference',ticks=280,wall_limit_ns=120_000_000_000,
                 screen=dict(start=dict(gaps_um=[90000,-90000])))
    signals = [[0]*14+[7,0] for _ in range(280)]
    signals[159][12] = 4
    blocks = [dict(applied='4'*64) for _ in range(14)]
    ref = dict(start=start,original=True,rescue=None,trace=dict(blocks=blocks),record=dict(signals=deepcopy(signals)))
    motion = dict(start=r.digest(start['screen']['start']),key=job['key'],commands=job['commands'],states='e'*64,
                  raw='5'*64,signals=signals,sim_us=14_000_000,delivered=['4'*64]*14)
    unit = dict(motion=motion,wall_ns=10,replay_ns=10,replayed=r.digest(motion))
    return job,ref,unit


class Gate(unittest.TestCase):
    def test_receipt(self):
        row = r.receipts(*fixture())
        self.assertEqual((row['strict'],row['after'],row['in_contact_at_fork']),(False,0,True))

    def test_prefix_and_time(self):
        for edit in (lambda m:m['signals'][159].__setitem__(12,0),lambda m:m['delivered'].__setitem__(7,'f'*64),
                     lambda m:m.update(sim_us=15_000_000),lambda m:m.update(start='b'*64),
                     lambda m:m.update(commands='a'*64)):
            job,ref,unit = fixture()
            edit(unit['motion'])
            unit['replayed'] = r.digest(unit['motion'])
            with self.assertRaises(ValueError):
                r.receipts(job,ref,unit)
        for edit in (dict(wall_ns=120_000_000_000),dict(replay_ns=True),dict(replayed='0'*64)):
            job,ref,unit = fixture()
            with self.assertRaises(ValueError):
                r.receipts(job,ref,dict(unit,**edit))

    def test_paired_cells(self):
        q = r.receipts(*fixture())
        rows = [dict(q,key=str((mode,cond,k)),condition=cond,mode=mode,side=k,prior_rescue=cond=='stall' or None)
                for k in (0,1) for mode in d.MODES for cond in d.live.SKILLS]
        card = r.summarize(rows)['cells']
        self.assertEqual(card['stall_worker']['original_rescues_retained'],[0,2])
        self.assertEqual(card['clean_exchange']['lost'],2)
        self.assertIsNone(card['clean_worker']['original_rescues_retained'])
        for alt in (rows[:-1],rows+[rows[0]],rows[:-1]+[dict(rows[-1],pair='other')],rows[:-1]+[dict(rows[-1],before=False)]):
            with self.assertRaises(ValueError):
                r.summarize(alt)

    def test_different_names_cannot_reissue(self):
        ref = dict(job=dict(key='z',request='r',pair='p',side=0,seed=1,screen='s'),condition='clean',
                   waits=dict(exchange=1,worker=1),trace=dict(commands='d'*64))
        self.assertEqual(d.bind(ref,'exchange','0'*64)['key'],d.bind(ref,'worker','0'*64)['key'])
        with self.assertRaises(ValueError):
            d.bind(ref,'worker','d'*64)


if __name__=='__main__':
    unittest.main()
