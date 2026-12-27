"""Blind Atlas release probe: replay the sensory decision, not the physics or the score."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
for sibling in ('codex-030-benchmark-execution', 'codex-031-atlas', 'codex-060-rua-aspire-worker-ipc',
                'codex-083-rua-aspire-host-condition-proxy'):
    sys.path.insert(0, str(HERE.parent / sibling))
import agent_protocol as wire
import release_forks as forks
import aspire_worker_ipc as ipc
from aspire_host_condition_proxy import _mask_rgb
from bank_audit import need, sha, encode
from route_worker import pin

PROTOCOL = 'codex-099-rua-atlas-release-feedback-v1'
KEYS = ('view/front/rgb', 'view/wrist/rgb', 'view/description')
ARMS = ('intact', 'swap_opening', 'mask_rgb')
SIDES = ('normal', 'fault')
PARENT = '0ed5dfd406764b6600eabad9990fd78ec7c09729023adfeb0dcce5ea3dcb6d92'


def sources():
    import vla_diag_atlas_rua_card as prior
    need(sha(encode(prior.build()) + b'\n') == PARENT, 'parent ledger changed')
    pairs = []
    for group, cases in [('dev', forks.live.PLAN), ('rest', forks.layouts.PLAN)]:
        rows, _ = forks.inputs(group)
        control = json.loads((forks.HERE / ('release_'+group+'.json')).read_bytes())
        for i, cell in enumerate(control['inventory']):
            if cell['reason'] != 'eligible':
                continue
            need(cell['matched'] is True, 'not a paired physical fork')
            pair = dict(group=group, branches=cell['branches'],
                        strict={k:cell['outcomes'][k]['strict'] for k in forks.TOOLS})
            for j, side in enumerate(SIDES):
                row = rows[2*i+j]
                need(row['key'] == cell[side], 'wrong input parent')
                k = row['online']['decisions'][2]
                meta = cases[2*i+j].meta(forks.live.words(row)[:2], k['opening'])
                pair[side] = dict(key=row['key'], init=row['init'], rgb=k['rgb'], meta=meta,
                                  query=k['reply']['query'], original=k['reply']['choice'])
            a, b = [pair[s]['meta'] for s in SIDES]
            need(dict(a, opening=b['opening']) == b and wire.text(a) != wire.text(b),
                 'history mismatch or ineffective scalar swap')
            pairs.append(pair)
    need([p['group'] for p in pairs] == ['dev']*3 + ['rest']*12, 'wrong panel')
    need(len({p[s]['query'] for p in pairs for s in SIDES}) == 30, 'duplicate original input')
    return pairs


def expected_meta(pair, side, arm):
    need(arm in ARMS and side in SIDES, 'invalid intervention')
    meta = pair[side]['meta'].copy()
    if arm == 'swap_opening':
        meta['opening'] = pair['fault' if side == 'normal' else 'normal']['meta']['opening']
    return meta


def generate(pair, side, arm, path):
    parent = pair[side]
    packet = (path / (parent['query']+'.bin')).read_bytes()
    need(sha(packet) == parent['query'], 'private source mismatch')
    stage, _, rgb = wire.unpack(packet)
    need(stage == 2 and forks.live.rgb_pins(rgb) == parent['rgb'] and
         wire.pack(parent['meta'], rgb) == packet, 'source history or RGB drift')
    pixels = [0, 0]
    if arm == 'mask_rgb':
        masked = np.stack([_mask_rgb(im, (.25,.25,.75,.75), 0.) for im in rgb])
        reference = rgb.copy()
        reference[:,64:192,64:192] = 0
        need(np.array_equal(masked, reference), 'mask geometry')
        pixels = [int(np.any(a != b, axis=-1).sum()) for a,b in zip(rgb, masked)]
        need(min(pixels)>0, 'no-op mask')
        rgb = masked
    meta = expected_meta(pair, side, arm)
    packet = wire.pack(meta, rgb)
    return dict(query=sha(packet), prompt=sha(wire.text(meta).encode()),
                rgb=forks.live.rgb_pins(rgb), pixels=pixels), packet


def inputs(path):
    rows, packets = [], {}
    for pair in sources():
        for side in SIDES:
            for arm in ARMS:
                value, packet = generate(pair, side, arm, path)
                key = sha(encode([value['prompt'],value['rgb']]))
                need(packets.setdefault(key,packet) == packet, 'ambiguous input identity')
                rows.append(dict(parent=pair[side]['key'], arm=arm, identity=key, **value))
    return rows, packets


def validate_gate(info):
    need(info['code'] == sha((HERE/'infer.py').read_bytes().replace(b'\r\n', b'\n')) and
         info['pin'] == pin()['revision'] and info['prompts'] == forks.live.PROMPTS and
         info['device'] == 'cpu' and 0 < info['threads'] <= 8 and info['dtype'] == 'bfloat16' and
         info['decoder'] == 'greedy_sdpa' and info['max_new_tokens'] == 12 and info['warmups'] == 2,
         'unexpected inference profile')
    a,b = info['checks']
    for result in (a,b):
        validate_reply(wire.synthetic(2), result)
    need(all(a['reply'][k] == b['reply'][k] for k in ('choice','tokens','response')), 'unstable control')


def validate_reply(packet, result):
    stage, prompt, _ = wire.unpack(packet)
    wire.check(stage, result['reply'])
    need(set(result) == {'reply','input_tokens','prompt'} and result['reply']['query'] == sha(packet) and
         result['prompt'] == sha(prompt.encode()) and type(result['input_tokens']) is int and
         result['input_tokens'] > 0, 'model did not acknowledge request')


def probe(packet, send, *, expected_stage=2):
    """The text fixture supplies only the packaging seam, never a service or a verdict."""
    stage, _, rgb = wire.unpack(packet)
    need(expected_stage in (2, 3) and stage == expected_stage, 'wrong stage')
    label = 'release' if stage == 2 else 'terminal'
    meta = json.loads(packet)['meta']
    results = []

    def read(frame, keys):
        need(frame == 0 and keys == KEYS, 'unexpected access')
        return dict(zip(keys, [rgb[0], rgb[1], meta]))

    def deny(*args):
        raise ValueError('read-only experiment')

    def gateway(method, options, images):
        need(not results and method == 'api.model.call' and options == {'meta':meta}
             and len(images) == 2, 'unregistered model request')
        decoded = []
        for image in images:
            with Image.open(BytesIO(image)) as im:
                need(im.format == 'PNG' and im.mode == 'RGB' and im.size == (256,256), 'bad camera')
                decoded.append(np.array(im))
        actual = wire.pack(options['meta'], np.stack(decoded))
        need(actual == packet, 'unexpected model-visible bytes')
        result = send(actual)
        validate_reply(actual, result)
        results.append(result)
        return dict(result=result['reply'], tokens=result['input_tokens'] + result['reply']['tokens'])

    with TemporaryDirectory() as tmp:
        root = ipc.external.synthetic_policy_root(Path(tmp)/'package')
        (root/'policy.py').write_bytes((HERE/'policy.py').read_bytes().replace(b'\r\n',b'\n'))
        receipt = ipc.run_external_policy(policy_root=root, policy_id=f'local-atlas-{label}-probe', phase='exam',
            seed=0, available_keys=KEYS, step_budget=0, observation_provider=read, action_executor=deny,
            model_provider=gateway, independent_check_passed=False, timeout_s=150,
            task=dict(suite=f'atlas-{label}-decision',task_id=0,seed_index=0,init_state_id=0,sealed_holdout_touched=False))
    trace = receipt['trace']
    need(len(results) == 1 and [v['op'] for v in trace['events']] == ['read','give_up'] and
         trace['events'][1]['declaration_source'] == 'adapter' and trace['events'][1]['reason'] == results[0]['reply']['choice']
         and trace['physical_trials'] == trace['model_scores'] == trace['timing']['simulation_steps'] == 0 and
         not trace['autonomous_success'] and not trace['model_usage']['by_source']['policy'], 'worker boundary drift')
    usage, = trace['model_usage']['by_source']['gateway']
    need(usage['latency_ms'] == trace['timing']['inference_wait_ms'] and
         receipt['transport']['worker_returncode'] == 0, 'unmetered response')
    return dict(**results[0], usage=usage, snapshot=trace['events'][0]['observation_ref'],
                trace=ipc.digest(trace), manifest=trace['manifest_sha256'])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private_packets', type=Path)
    rows, unique = inputs(ap.parse_args().private_packets)
    print('slots',len(rows),'unique',len(unique),'manifest',sha(encode(rows)))
