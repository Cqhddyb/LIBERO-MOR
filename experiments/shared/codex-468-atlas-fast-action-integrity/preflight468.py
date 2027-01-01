"""CPU-only end-to-end SDK transform check with artificial observations and tokens.

Run from an isolated, preverified offline runtime. No model, simulator or service.
"""
from __future__ import annotations

from contextlib import redirect_stdout
import dataclasses
import datetime
from importlib.metadata import version
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts')]
import codec468 as c
import vla_diag_pi0_fast_chunk as p
from vla_diag_fast_integrity import check

ADAPTER = '21a17ceaa2b36f10feea1152e1c480a995913fe81e8f4b1d92cda23064bfb81a'
CALIBRATION = '0c08732f1353db90159b8b4c2461e75c032007a5ef8f90fa19ca5c36dcd47023'
VIEWS = ('base_0_rgb', 'left_wrist_0_rgb', 'right_wrist_0_rgb')
FIELDS = {'image', 'image_mask', 'state', 'tokenized_prompt', 'tokenized_prompt_mask',
          'token_ar_mask', 'token_loss_mask'}
CHANGES = {'front': ['front'], 'wrist': ['wrist'], 'language': ['prefix'], 'position': ['prefix', 'state']}


def require_offline():
    check(__debug__ and sys.flags.dont_write_bytecode and sys.flags.isolated, 'use -B -I without optimization')
    check(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('JAX_PLATFORMS') == 'cpu'
          and os.environ.get('HF_HUB_OFFLINE') == os.environ.get('TRANSFORMERS_OFFLINE') == '1', 'CPU offline only')
    check(not any(k.split('.')[0] in ('openpi', 'openpi_client', 'jax', 'mujoco', 'robosuite', 'libero')
                  for k in sys.modules), 'preloaded module')


def case(name, norm):
    check(name == 'base' or name in CHANGES, 'unexpected case')
    i, j = np.indices((256, 256))
    a = np.stack((i, j, 3*i + j), axis=2).astype(np.uint8)
    b = np.stack((j, 5*i + j, 255-i), axis=2).astype(np.uint8)
    pos = np.array(norm['state']['mean'][:3], np.float32)
    if name == 'position':
        pos[0] += .5 * norm['state']['std'][0]
    return {p.FRONT: 255-a if name == 'front' else a, p.WRIST: 255-b if name == 'wrist' else b,
            'robot0_eef_pos': pos, 'robot0_eef_quat': np.array([1., 0., 0., 0.], np.float32),
            'robot0_gripper_qpos': np.array([.02, -.02], np.float32),
            'instruction': ' Put the red_cube onto the left tray. ' if name != 'language'
                           else ' Move the yellow_block to the right shelf. '}


def prediction(obs, norm, pal):
    # Direct formulas for this fixed quaternion and two square raw images.
    def image(view):
        rotated = Image.fromarray(obs[view]).transpose(Image.Transpose.ROTATE_180)
        return np.asarray(rotated.resize((224, 224), Image.Resampling.BILINEAR))
    raw = np.array([*obs['robot0_eef_pos'], np.pi, 0, 0, *obs['robot0_gripper_qpos']], np.float32)
    stats = norm['state']
    state = (raw - np.array(stats['mean'])) / (np.array(stats['std']) + 1e-6)
    bins = np.floor((state + 1) * 128).clip(-1, 255).astype(int)
    text = obs['instruction'].strip().lower().replace('_', ' ')
    words = pal.encode('Task: ' + text + ', State: ' + ' '.join(map(str, bins)) + ';\n', add_bos=True)
    check(0 < len(words) < 180, 'unexpected prefix length')
    return dict(image=dict(zip(VIEWS, (image(p.FRONT), image(p.WRIST), np.zeros((224, 224, 3), np.uint8)))),
                image_mask=dict.fromkeys(VIEWS, np.bool_(True)), state=state,
                tokenized_prompt=np.array(words + [0] * (180-len(words))), tokenized_prompt_mask=np.arange(180) < len(words),
                token_ar_mask=np.zeros(180, int), token_loss_mask=np.zeros(180, bool))


def same(a, b):
    return a.shape == b.shape and a.dtype == b.dtype and a.tobytes() == b.tobytes()


def verify_packet(packet, ref):
    check(set(packet) == FIELDS, 'unexpected model input fields')
    for key in ('image', 'image_mask'):
        check(set(packet[key]) == set(VIEWS), 'camera keys')
        for view in VIEWS:
            check(same(np.asarray(packet[key][view]), ref[key][view]), key + ': ' + view)
    for key in FIELDS - {'image', 'image_mask'}:
        check(same(packet[key], ref[key]), key)
    return {'front': packet['image'][VIEWS[0]].tobytes(), 'wrist': packet['image'][VIEWS[1]].tobytes(),
            'state': packet['state'].tobytes(),
            'prefix': (packet['tokenized_prompt'].tobytes(), packet['tokenized_prompt_mask'].tobytes())}


def verify_inputs(transform, norm, pal):
    lengths, changed = {}, {}
    for name in ['base', *CHANGES]:
        obs = case(name, norm)
        ref = prediction(obs, norm, pal)
        packet = transform(p.observation(obs))
        fields = verify_packet(packet, ref)
        lengths[name] = int(packet['tokenized_prompt_mask'].sum())
        if name == 'base':
            baseline, state = fields, packet['state'].astype(np.float32)
        else:
            changed[name] = sorted(k for k in fields if fields[k] != baseline[k])
    check(changed == CHANGES, 'single-factor isolation failed')
    return state, dict(prefix_lengths=lengths, changed=changed, inputs=len(lengths), image_slots=3,
                       image_masks=[True]*3, placeholder_zero=True)


def expected_actions(normalized, state, norm):
    # State has already crossed the JAX float32 boundary, before inverse scaling.
    def invert(key, x):
        s = norm[key]
        return x * (np.array(s['std']) + 1e-6) + np.array(s['mean'])
    actions = invert('actions', normalized)
    actions[:, :6] += invert('state', state)[:6]
    return actions


def verify_actions(native, observed, sent, expect, event, row):
    check(set(native) == set(observed) == {'actions'}, 'output fields')
    check(same(native['actions'], observed['actions']) and same(native['actions'], expect), 'absolute actions')
    raw = expect.astype(np.float32)
    clipped = np.clip(raw, -1., 1.)
    check(same(sent, clipped), 'clipped actions')
    counts = raw != clipped
    for key in ('coefficients', 'status', 'normalized_sha256', 'normalized_zero'):
        check(event[key] == row[key], 'different FAST branch or values')
    check(event['native_sha256'] == p.integrity.digest(raw) and event['sent_sha256'] == p.integrity.digest(sent)
          and event['ticks_clipped'] == int(counts.any(axis=1).sum())
          and event['channels_clipped'] == counts.sum(axis=0).tolist()
          and event['nonzero_grip_ticks'] == int(np.count_nonzero(clipped[:, 6]))
          and event['nonzero_ticks'] == int((clipped != 0).any(axis=1).sum()), 'incorrect clipping record')


def verify_outputs(tf, decode, stats, outputs, norm, state):
    rows = json.loads(c.fixed(HERE/'calibration.json', CALIBRATION, True))['rows']
    reference = {r['case']: r for r in rows if r['state'] == 0}
    audit = p.integrity.ObservedDecoder(decode.tokenizer)
    watched = dataclasses.replace(decode, tokenizer=audit)
    after = [tf.Unnormalize(stats, use_quantiles=False), *outputs]
    # Capture the decoded tensor of the reference path by copy, never decode twice per path.
    saved = []

    def capture(data):
        saved.append(data['actions'].copy())
        return data

    native = tf.compose([decode, capture, *after])
    observed = tf.compose([watched, *after])
    records = {}
    for name, seq in c.samples(decode.tokenizer):
        check(name in reference and name not in records, 'unexpected artificial sample')
        tok = np.array(seq, np.int32)
        with redirect_stdout(io.StringIO()):
            left = native(dict(actions=tok.copy(), state=state.copy()))
        right = observed(dict(actions=tok.copy(), state=state.copy()))
        sent, event = audit.finish(right['actions'])
        check(len(saved) == 1 and p.integrity.digest(saved[0]) == event['normalized_sha256'], 'reference mismatch')
        expected = expected_actions(saved.pop(), state, norm)
        verify_actions(left, right, sent, expected, event, reference[name])
        records[name] = {k: event[k] for k in ('status', 'coefficients', 'ticks_clipped', 'nonzero_grip_ticks')}
    check(len(records) == 6 and records.keys() == reference.keys(), 'incomplete paired comparison')
    return records


def inspect(source, root, pal, codec):
    require_offline()
    p.verify_code()
    c.fixed(Path(p.__file__), ADAPTER, True)
    doc = p.source_record(HERE/'sources.json')
    check(p.files.sha(pal) == doc['paligemma'], 'base tokenizer')
    roots = (source/'src/openpi', source/'packages/openpi-client/src')
    code = {f.relative_to(source).as_posix(): p.files.sha(f) for d in roots for f in p.files.tree(d, '.py')}
    check(len(code) == 68 and p.files.digest(code) == doc['openpi_python'], 'SDK mismatch')
    asset, = [o for o in doc['objects'] if o['path'].endswith('/norm_stats.json')]
    check(p.files.tree(root, '') == [root/asset['path']], 'expected only the normalization file')
    norm = json.loads(c.fixed(root/asset['path'], asset['sha256']))['norm_stats']
    sys.path[:0] = [str(source/'src'), str(source/'packages/openpi-client/src')]
    import jax
    import sentencepiece
    check({d.platform for d in jax.devices()} == {'cpu'} and not jax.config.x64_enabled, 'CPU float32 required')
    with patch.object(datetime, 'UTC', datetime.timezone.utc, create=True):
        from openpi.shared import download
        from openpi.training import config, checkpoints
        from openpi.policies import policy
        from openpi.models import model, tokenizer
        from openpi import transforms as tf
    p.files.sources(source, code)
    cfg = config.get_config('pi0_fast_libero')
    check(cfg.name == 'pi0_fast_libero' and cfg.model.model_type == model.ModelType.PI0_FAST
          and (cfg.model.action_dim, cfg.model.action_horizon, cfg.model.max_token_len) == (7, 10, 180)
          and cfg.data.extra_delta_transform is True and cfg.data.repo_id == 'physical-intelligence/libero'
          and callable(policy.Policy.infer), 'unexpected SDK config')
    with p.files.local_only(download, cfg, root, pal), patch.object(
            tokenizer.AutoProcessor, 'from_pretrained', p.processor_factory(codec, doc)):
        data = cfg.data.create(cfg.assets_dirs, cfg.model)
        check(data.asset_id == cfg.data.repo_id and data.norm_stats is not None, 'data config')
        stats = checkpoints.load_norm_stats(root/'assets', data.asset_id)
        decode, = data.model_transforms.outputs
        check(isinstance(decode, tf.ExtractFASTActions) and isinstance(decode.tokenizer, tokenizer.FASTTokenizer),
              'wrong decoder')
        transform = tf.compose([tf.InjectDefaultPrompt(None), *data.data_transforms.inputs,
                                tf.Normalize(stats, use_quantiles=False), *data.model_transforms.inputs])
        words = sentencepiece.SentencePieceProcessor(model_proto=pal.read_bytes())
        state, inputs = verify_inputs(transform, norm, words)
        records = verify_outputs(tf, decode, stats, data.data_transforms.outputs, norm, state)
    p.files.sources(source, code)
    check(not {'mujoco', 'robosuite', 'libero'}.intersection(sys.modules), 'unexpected simulator')
    return dict(schema='atlas-fast-preflight-1', sources=p.SOURCES, adapter=ADAPTER, calibration=CALIBRATION,
                sdk_files=len(code), packages={k: version(k) for k in ('jax', 'numpy', 'pillow', 'sentencepiece',
                'transformers', 'scipy', 'tokenizers', 'flax', 'orbax-checkpoint')}, **inputs,
                normalization='historical z-score + extra delta', output_pairs=len(records), outputs=records,
                models_loaded=0, policy_requests=0, physical_trials=0, authorized=False, score=None)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'norm-only-root', 'pal', 'codec'):
        parser.add_argument('--'+name, required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.source, args.norm_only_root, args.pal, args.codec), sort_keys=True))
