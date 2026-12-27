from copy import deepcopy
import unittest

import card110 as card


class WorkspaceCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.proof = card.dispatch()
        cls.tasks, cls.pin = card.roster(cls.plan, cls.proof)

    def test_shared_not_missing_as_zero(self):
        report = card.summary({})
        self.assertEqual((report['measured'], report['new_requests'], report['reused']), (5, 1, 4))
        self.assertEqual(len(report['pending']), 75)
        self.assertIsNone(report['scores'])
        self.assertFalse(report['complete'])
        self.assertEqual(report['layers']['shared_first']['cost']['requests'], 24)
        self.assertEqual(report['layers']['AT08s']['cost']['requests'], 96)

    def test_context_and_task_denominators(self):
        cells = []
        for item in self.tasks['items']:
            scene = card.bank.SCENES[item['scene_id']]
            t, d = scene.assignments(item['goal'])[0]
            cells.append(dict(workspace=scene.arena, object=t, destination=d, semantic=item['semantic'],
                              instruction=scene.detail(item['goal'])['instruction'], strict=scene.arena == 'living'))
        result = card.contexts(cells)
        self.assertEqual(result['plate']['varies']['n'], 10)
        self.assertEqual(result['basket']['any_room']['n'], 10)
        self.assertEqual(result['wooden_tray']['any_room']['n'], 0)
        self.assertEqual(result['any_room']['d'], 30)
        self.assertEqual(result['any_room']['n'], 20)
        self.assertEqual(result['every_room']['n'], 0)
        for altered in (cells[:-1], cells+[cells[0]], [dict(cells[0], strict=None)]+cells[1:],
                        [dict(cells[0], instruction='different')]+cells[1:]):
            with self.assertRaises(ValueError):
                card.contexts(altered)

    def test_old_key_and_profile(self):
        old = card.inherited(self.plan, self.proof)
        old[0] = old[4]
        with self.assertRaises(ValueError):
            card.combine(self.plan, self.proof, old, {i: 'ref' for i in old})
        profile = card.read(card.base.HERE/'tbd_native_gate.json')
        card.validate_profile(profile)
        bad = deepcopy(profile)
        bad['rows'][1]['chunk'] = '1'*64
        with self.assertRaises(ValueError):
            card.validate_profile(bad)

    def test_secondary_profile_and_independent_render_pins(self):
        import gzip
        import json
        doc = json.loads(gzip.decompress((card.HERE/'alternate.json.gz').read_bytes()))
        self.assertEqual(card.validate_profile(doc['profile']), card.PROFILES['alternate'])
        bad = deepcopy(self.proof)
        bad['rows'][10]['gpu'][0]['rgb']['agentview'] = '1'*64
        with self.assertRaises(ValueError):
            card.check_bindings(bad)
        # Valid synthetic responses, but on the wrong device stratum.
        doc['profile'] = card.read(card.base.HERE/'tbd_native_gate.json')
        for m in doc['metadata']:
            m['profile'] = card.PROFILES['reference']
        with self.assertRaisesRegex(ValueError, 'device response'):
            card.validated(self.plan, self.proof, 'alternate', doc)
