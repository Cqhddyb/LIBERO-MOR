from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read319 import card, frames, grant, opportunities as api, PILOT, pin, report, roster, score


def synthetic():
    """Keep only the historical first 280 ticks. No second move and no completion."""
    rows = []
    for t in roster('pilot',PILOT):
        old = frames.inputs()[1][t['source']['index']]['physical']
        stream = score.segment(old['streams'],280)
        for field in ('atoms','fingers'):
            for k in stream[field]:
                stream[field][k] += '0'*560
        spare = card.names(t['scene'])[-1]
        contact = 840-stream['fingers'][spare].count('0')
        stream['collateral'] = dict(contact_ticks=contact,minimal_effect=contact<=2,by_body={spare:dict(
            max_mm=0,max_deg=0,within_limits=True,contact_ticks=contact)})
        d = dict(commands=[t['source']['prefix'],pin(1),pin(2)],states=[pin(k) for k in range(3)],
                 ends=[t['handback'],pin(4),pin(5)],modes=['prefix','idle' if t['arm'] in score.ARMS[:2]
                 else 'unsupported','unsupported'],streams=stream,sim_us=42000000,
                 events=[old['events'][0],[None]*3,[None]*3])
        rows.append(dict(ticket=t,physical=d,replay=pin(d),elapsed_ns=[1,2,3]))
    return rows


class TestOpportunities(unittest.TestCase):
    def test_fixed_second(self):
        arms = {a:dict(start='ready',**dict.fromkeys(api.METRICS,a in ('keep','both'))) for a in score.ARMS}
        a,b = score.GOALS
        self.assertEqual(api.paths(a,a,arms)['paths']['strict'],'wait_only')
        self.assertEqual(api.paths(a,b,arms)['paths']['strict'],'retry_only')
        arms['keep']['start'] = 'wrong_bin'
        with self.assertRaises(ValueError):
            api.paths(a,b,arms)

    def test_all_outcome_patterns(self):
        for u,v in product(api.PATHS,repeat=2):
            a = dict(start='ready',paths=dict(strict=u))
            b = dict(start='wrong_bin',paths=dict(strict=v))
            answer = api.category([a,b],'strict')
            self.assertEqual(answer,api.category([b,a],'strict'))
            self.assertEqual(answer=='must_switch',(u,v)==('wait_only','retry_only'))
            self.assertEqual(answer=='missing_path','neither' in (u,v))
            self.assertEqual(api.category([a,a],'strict'),'same_state')
            self.assertEqual(api.category([a,dict(b,start='unconfirmed')],'strict'),'unresolved')

    def test_denominators(self):
        rows = synthetic()
        counts = report('pilot',PILOT,rows)
        self.assertEqual(counts['evidence']['control_ticks'],32*840)
        self.assertEqual(counts['opportunities']['intent_positions'],16)
        for g in counts['opportunities']['pairs'].values():
            self.assertEqual(g['strict']['missing_path'],8)
            self.assertEqual(g['strict']['must_switch'],0)
        self.assertIsNone(counts['opportunities']['participant_score'])

    def test_missing_or_future(self):
        rows = synthetic()
        for incomplete in (rows[1:],rows[:8],rows[:31]+rows[:1],rows[::-1]):
            with self.assertRaises(ValueError):
                report('pilot',PILOT,incomplete)
        # Tampering with a 560-tick receipt cannot be excused by updating its checksum.
        row = rows[1]
        row['physical']['states'][1] = pin(99)
        row['replay'] = pin(row['physical'])
        with self.assertRaises(ValueError):
            report('pilot',PILOT,rows)

    def test_source(self):
        for args in [('pilot',pin('bad')),('pilot',PILOT,pin('foreign')),('rest',PILOT),('rest',PILOT,pin(5))]:
            with self.assertRaises(ValueError):
                grant(*args)
        rows = synthetic()
        rows[0]['physical']['streams']['atoms']['ap'] = '0'*840
        rows[0]['replay'] = pin(rows[0]['physical'])
        with self.assertRaises(ValueError):
            report('pilot',PILOT,rows)


if __name__=='__main__':
    unittest.main()
