"""Test the separate scoring step. Do not mutate or regenerate the committed decisions."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import score324 as s


def data(choice,values):
    records = {}
    for i,(initial,where) in enumerate(zip(s.h.base.GOALS,('ready','wrong_bin'))):
        a,b = values[2*i:2*i+2]
        ops = dict(wait=dict(strict=a),retry=dict(strict=b))
        paths = dict(start=where,paths=dict(strict=s.OP.PATHS[int(a)+2*int(b)]))
        records[0,'ap-br',initial] = dict(text='one',seen=True,choice=choice,paths=paths,
                                         outcomes=dict(ops,text=ops[choice]))
    return records


class Locked(unittest.TestCase):
    def test_all_paired_responses(self):
        for bits in product([False,True],repeat=4):
            for choice in ('wait','retry'):
                item = s.summarize(data(choice,bits),'strict')
                rule = item['rules']['text']
                n = int(choice=='retry')
                self.assertEqual(rule['positions']['passed'],int(bits[n])+int(bits[n+2]))
                self.assertEqual(rule['pairs']['passed'],int(bits[n] and bits[n+2]))
                self.assertEqual(item['text_minus'][choice]['net'],0)
                if bits==(True,False,False,True):
                    self.assertEqual(rule['required'],dict(n=1,passed=0,rate=0.0))
                else:
                    self.assertEqual(rule['required'],dict(n=0,passed=0,rate=None))

    def test_missing_or_leaked_choice(self):
        rows = data('wait',[True]*4)
        key = next(iter(rows))
        rows[key]['choice'] = 'retry'
        with self.assertRaises(ValueError):
            s.summarize(rows,'strict')
        del rows[key]
        with self.assertRaises(ValueError):
            s.summarize(rows,'strict')

    def test_turnover_before_net(self):
        self.assertEqual(s.differences([True,False],[False,True]),dict(gain=1,loss=1,net=0,net_rate=0.0))
        self.assertIsNone(s.differences([],[])['net_rate'])
        for y in ([1],[True,False],[None]):
            self.assertRaises(ValueError,s.differences,[True],y)

    def test_positions_from_raw_order(self):
        # No route() or policy fitting here. The four rows per prefix are ordered by 319.
        answers = s.panel.read(s.HERE/'decisions.json.gz')
        raw = s.panel.read(s.panel.CONTROL/'rest.json.gz')
        stored = s.panel.read(s.HERE/'transfer.json')['groups']['all']['outcomes']
        self.assertEqual(s.pin(answers),s.DECISIONS)
        self.assertEqual(s.pin(raw),s.CONTROLS)
        hits = {m:{k:[] for k in s.RULES} for m in s.OP.METRICS}
        for i,a in enumerate(answers):
            four = raw[4*(i//2):4*(i//2+1)]
            self.assertEqual([r['ticket']['arm'] for r in four],['keep','reroute_b','regrasp_a','both'])
            dest = 'r' if a['second']=='basket' else 'p'
            goal = 'ap-br' if dest=='r' else 'ar-bp'
            off = int(four[0]['ticket']['branch']!=goal)
            for k,flip in [('wait',False),('retry',True),('text',a['first']=='retry')]:
                picked = four[off+2*flip]
                t,d = picked['ticket'],picked['physical']
                r = s.ref.card.adjudicate(goal,s.ref.card.names(t['scene']),t['arm'],
                                           d['streams'],d['events'],d['modes'])
                for m in s.OP.METRICS:
                    hits[m][k].append(r[m])
        for m,group in hits.items():
            for k,flags in group.items():
                pairs = sum(flags[i] and flags[i+2] for i in range(640) if i%4<2)
                self.assertEqual(sum(flags),stored[m]['rules'][k]['positions']['passed'])
                self.assertEqual(pairs,stored[m]['rules'][k]['pairs']['passed'])


if __name__=='__main__':
    unittest.main()
