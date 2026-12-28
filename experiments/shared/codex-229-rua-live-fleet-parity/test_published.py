"""Published results include actual serial and parallel receipts, not the unit fixture."""
import unittest

from card229 import HERE, audit, fleet, locked, verify


class Published(unittest.TestCase):
    def test_complete(self):
        for part,n in [('pilot',8),('transfer',32)]:
            c = verify(part)
            self.assertEqual((c['paired'], c['reverse_batches'], c['episodes']), (n,n//4,2*n))
            self.assertEqual((c['wrong_slot'],c['spent'],c['stale']), (n,n*2,n*2-4))
            self.assertEqual((c['reads'],c['captures']), (32*n,16*n))
            for mode in ('serial','fleet'):
                self.assertEqual(c['modes'][mode]['sim_seconds'],n*14)
            self.assertTrue(all(w['all_pending_ns']>0 for w in c['windows']))

    def reject(self, mutate):
        data = fleet.read(HERE/'pilot.json')
        mutate(data['waves'][1])
        for verify_one in (lambda: audit('pilot',data),lambda: fleet.score(locked('pilot'),data)):
            with self.assertRaises(ValueError):
                verify_one()

    def test_replication_cannot_hide_error(self):
        self.reject(lambda w: [w[m][0]['trace'].update(states='a'*64) for m in ('serial','fleet')])
        self.reject(lambda w: [w[m][2]['trace']['views'][1]['rgb'].reverse() for m in ('serial','fleet')])

    def test_false_concurrency(self):
        self.reject(lambda w:w['fleet'][0]['ns'].update(sent=w['fleet'][1]['ns']['sent']))
        self.reject(lambda w:w['fleet'][3]['ns'].update(submitted=w['fleet'][3]['ns']['sent']))

    def test_stale_slot(self):
        self.reject(lambda w:w['fleet'][2]['guard'].update(prior=w['fleet'][0]['episode']))
        self.reject(lambda w:w['serial'][0].update(episode=w['fleet'][0]['episode']))
