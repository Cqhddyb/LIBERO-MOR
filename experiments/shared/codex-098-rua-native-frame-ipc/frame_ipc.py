"""Run a diagnostic child on the two real views. Never start an ASPIRE agent."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from capture import CAMERAS, D, KEY, array_hash, require

HERE = Path(__file__).resolve().parent
for folder in ['codex-060-rua-aspire-worker-ipc', 'codex-083-rua-aspire-host-condition-proxy']:
    sys.path.insert(0, str(HERE.parent/folder))
import aspire_worker_ipc as ipc
from aspire_host_condition_proxy import ConditionConfig, wrap_api

VIEWS = ('view/front/rgb', 'view/wrist/rgb')
WORKER = '''
from hashlib import sha256
from io import BytesIO
import json
import numpy as np
from PIL import Image

class BasePolicy:
    pass

class Policy(BasePolicy):
    def __init__(self, api):
        self.api = api

    async def handshake(self):
        return tuple(self.api.policy_available_keys)

    async def interact(self):
        keys = ['view/front/rgb', 'view/wrist/rgb']
        first = await self.api.read(keys, capture_ref=True)
        raw, ref = first.result
        encoded = await self.api.read(keys, ref=ref, encoded=True, capture_ref=True)
        if first.id != ref or encoded.id != ref or encoded.result['observation_ref'] != ref:
            raise RuntimeError('frame reference drift')
        views = {}
        if first.attachments or len(encoded.attachments) != len(keys):
            raise RuntimeError('wrong attachment count')
        for i, key in enumerate(keys):
            item = encoded.result['items'][key]
            if item['format'] != 'png' or item['index'] != i:
                raise RuntimeError('bad attachment descriptor')
            rgb = raw[key]
            if rgb.dtype != np.uint8 or rgb.shape != (256,256,3):
                raise RuntimeError('wrong camera format')
            with Image.open(BytesIO(encoded.attachments[item['index']])) as im:
                if im.format != 'PNG' or not np.array_equal(np.asarray(im), rgb):
                    raise RuntimeError('decoded camera mismatch')
            views[key] = sha256(rgb.tobytes()).hexdigest()
        raw[keys[0]][:] = 0
        reread = (await self.api.read(keys[0], ref=ref)).result
        if sha256(reread.tobytes()).hexdigest() != views[keys[0]]:
            raise RuntimeError('frame mutated on reread')
        try:
            await self.api.read([keys[0], 'robot/state'], ref=ref)
        except Exception as error:
            if 'unauthorized read' not in str(error):
                raise
        else:
            raise RuntimeError('partial batch unexpectedly allowed')
        await self.api.give_up(reason=json.dumps(views, sort_keys=True))
'''


@dataclass(frozen=True)
class Camera:
    rgb: np.ndarray


@dataclass(frozen=True)
class Frame:
    cameras: dict[str, Camera]


class SingleCapture:
    def __init__(self, rgb):
        self.frame = Frame({key:Camera(v) for key, v in rgb.items()})
        self.calls = 0

    def get_observation(self):
        self.calls += 1
        require(self.calls == 1, 'provider called on a pinned reread or denied batch')
        return self.frame


def no_actions(*args, **kwargs):
    raise ValueError('read-only worker cannot act')


def probe(rgb, condition):
    with TemporaryDirectory() as tmp:
        policy = ipc.external.synthetic_policy_root(Path(tmp)/'policy')
        (policy/'policy.py').write_text(WORKER, encoding='utf8')
        source = SingleCapture(rgb)
        api, recorder = wrap_api(source, ConditionConfig(condition, 0, KEY), Path(tmp)/'host')

        def provider(frame, keys):
            require(frame == 0 and set(keys) == set(VIEWS), 'unexpected host fetch')
            obs = api.get_observation()
            return {key:obs.cameras[key].rgb for key in keys}

        result = ipc.run_external_policy(policy_root=policy, policy_id='frame-test', phase='exam', seed=0,
            available_keys=VIEWS, step_budget=0, observation_provider=provider, action_executor=no_actions,
            task=dict(suite='libero_spatial', task_id=1, seed_index=0, init_state_id=16, sealed_holdout_touched=False),
            independent_check_passed=False, timeout_s=30)
        events = result['trace']['events']
        require([e['op'] for e in events] == ['read']*4 + ['give_up'], 'unexpected worker actions')
        require(events[3]['delivered_keys'] == [] and events[3]['denied_keys'] == ['robot/state'], 'permission drift')
        require(len({e['observation_ref'] for e in events[:3]}) == 1 and len(recorder.events) == 1,
                'pinned snapshot mismatch')
        require(result['score_boundary']['model_scores'] == result['score_boundary']['physical_trials'] == 0,
                'diagnostic child must not be scored')
        hashes = json.loads(events[-1]['reason'])
        delta = {}
        for key in VIEWS:
            expected = rgb[key].copy()
            if condition == 'vision_occlusion':
                expected[64:192, 64:192] = 0
            require(hashes[key] == sha256(expected.tobytes()).hexdigest(), 'pixel mismatch')
            delta[key] = int(np.any(expected != rgb[key], axis=-1).sum())
        return dict(condition=condition, worker_rgb_sha256=hashes, pixel_changes=delta,
                    host_fetches=source.calls, observation_ref=events[0]['observation_ref'],
                    decoded_and_png_equal=True, pinned_reread_equal=True, unauthorized_batch_deliveries=0)


def measure(path):
    trace = json.loads(gzip.decompress((D/'evidence/traces/libero_spatial'/(KEY+'.json.gz')).read_bytes()))
    with np.load(path, allow_pickle=False) as capture:
        need_hashes = trace['frames'][0]['images']
        require(str(capture['initial_state_sha256']) == trace['initial_state_sha256'], 'wrong physical state')
        rgb = {k:capture[name] for k, name in zip(VIEWS, CAMERAS, strict=True)}
    actual = {n:array_hash(rgb[k]) for k, n in zip(VIEWS, CAMERAS, strict=True)}
    require(actual == need_hashes, 'frame identity drift; do not substitute a different capture')
    trials = [probe(rgb, cond) for cond in ('clean', 'vision_occlusion')]
    require(all(v > 0 for v in trials[1]['pixel_changes'].values()), 'no-op mask')
    return dict(source=KEY, initial_state_sha256=trace['initial_state_sha256'], source_array_sha256=actual,
                source_plan=trace['plan_sha256'], ipc=ipc.IPC_REVISION, images='two 256x256 uint8 HWC cameras',
                worker='synthetic read-only process, not ASPIRE', results=trials,
                physical_rollouts=0, model_calls=0, model_scores=0, official_plugin_tested=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frame', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    data = measure(args.frame)
    out = HERE/'frame_check.json'
    if args.write:
        with out.open('x', encoding='utf8', newline='\n') as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write('\n')
    require(json.loads(out.read_bytes()) == data, 'output drift')
    print(json.dumps(data, indent=2))
