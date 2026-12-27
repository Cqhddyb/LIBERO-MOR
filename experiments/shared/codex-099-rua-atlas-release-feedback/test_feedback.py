"""Synthetic worker, accounting and replay roster regressions. No weights or simulator."""
import asyncio
import unittest
from feedback import (ipc, wire, sha, sources, probe, expected_meta, KEYS)


def dummy(packet):
    reply = dict(query=sha(packet), choice='RETRACT', tokens=3, response='1'*64, ms=.01)
    return dict(input_tokens=5, reply=reply, prompt=sha(wire.unpack(packet)[1].encode()))


class TestFeedback(unittest.TestCase):
    def test_private_source_not_needed_to_verify_public_pairs(self):
        pairs = sources()
        self.assertEqual(len(pairs),15)
        for pair in pairs:
            self.assertNotEqual(pair['normal']['meta']['opening'],pair['fault']['meta']['opening'])
            self.assertEqual(expected_meta(pair,'normal','swap_opening'),pair['fault']['meta'])
            self.assertEqual(expected_meta(pair,'normal','mask_rgb'),pair['normal']['meta'])

    def test_process(self):
        item = probe(wire.synthetic(2), dummy)
        self.assertEqual(item['usage']['tokens'], 8)
        self.assertEqual(item['usage']['response_sha256'], ipc.digest(item['reply']))

    def test_gateway_repeated_prompt_and_changed_images(self):
        async def check():
            cfg = ipc.HostConfig(phase='exam', seed=0, task=dict(suite='test', task_id=0, seed_index=0,
                init_state_id=0, sealed_holdout_touched=False), available_keys=KEYS, step_budget=0, manifest_sha256='1'*64)
            host = ipc.LiveHost(cfg, observation_provider=None, action_executor=None)
            api = ipc.AspireHostApi(host, model_provider=lambda *args: dict(result='X', tokens=1))
            for image in (b'a', b'a', b'b'):
                await api.model.call(images=[image], text='same')
            await api.give_up()
            trace = host.build_trace(independent_check_passed=False)
            rows = trace['model_usage']['by_source']['gateway']
            self.assertEqual(len({r['call_id'] for r in rows}),3)
            self.assertEqual(len({r['prompt_sha256'] for r in rows}),2)
            self.assertAlmostEqual(trace['timing']['inference_wait_ms'],sum(r['latency_ms'] for r in rows))
        asyncio.run(check())


if __name__ == '__main__':
    unittest.main()
