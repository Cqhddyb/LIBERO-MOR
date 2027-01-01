"""Trusted pi0_fast_libero adapter for the VLA-Diag worker. Offline JAX only.

Private event log, no task IDs or simulator imports. The organizer must reserve
all real requests independently. This module is not a launch authorization.
"""
from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vla_diag_fast_integrity as integrity
import vla_diag_pi05_chunk as files  # generic pinned OpenPI file utilities only
from vla_diag_fast_integrity import check

CHECKPOINT = None  # fail closed until a complete 14-object snapshot is verified
INTERFACE = dict(name='pi0-fast-libero-JAX', wrist=True, uses_language=True, uses_proprio=True,
                 horizon=10, revision=CHECKPOINT)
SEED = 60500
FRONT, WRIST = 'agentview_image', 'robot0_eye_in_hand_image'
PROP = {'robot0_eef_pos': 3, 'robot0_eef_quat': 4, 'robot0_gripper_qpos': 2}
CODE = {'vla_diag_pi05_chunk.py': '4611101f92a36592f40daad2c2e169a3dca3a08103314900faedb1e2e858cbfb',
        'vla_diag_fast_integrity.py': 'ceb6f10f7fcfd533fac5f6ecc15903efa7f0cf05ac98fd3b15b61dec99e6ea3f',
        'vla_diag_worker.py': '4b6b5d205d0334bbcd78fb99c6361d07f5a0a918d132a3b473b79a3fc1dc62af'}
SOURCES = '7e9bceeba4d17c0323356aba795937a2906a0fc18d8a39ea185bc96e02aec27c'


def observation(obs):
    check(type(obs) is dict and set(obs) == {'instruction', FRONT, WRIST, *PROP}, 'expected six public fields')
    text = obs['instruction']
    check(type(text) is str and text.strip() and '\0' not in text and len(text.encode()) <= 2048, 'instruction')
    for name, size in PROP.items():
        x = obs[name]
        check(type(x) is np.ndarray and x.dtype == np.float32 and x.shape == (size,) and np.isfinite(x).all(),
              'invalid proprioception')
    pos, quat, grip = [obs[name] for name in PROP]
    check(.999 <= float(np.linalg.norm(quat)) <= 1.001, 'unit xyzw quaternion required')
    q = quat.astype(np.float64)
    w = np.clip(q[3], -1., 1.)
    d = np.sqrt(max(0., 1. - w*w))
    aa = np.zeros(3, np.float32) if d < 1e-8 else (q[:3]*2.*np.arccos(w)/d).astype(np.float32)

    def rgb(name):
        v = obs[name]
        check(type(v) is np.ndarray and v.shape == (256, 256, 3) and v.dtype == np.uint8, 'unrotated RGB256')
        # Preserve 002: rotate both raw views here, resize only inside ModelTransformFactory.
        return np.ascontiguousarray(v[::-1, ::-1])
    return {'prompt': text, 'observation/image': rgb(FRONT), 'observation/wrist_image': rgb(WRIST),
            'observation/state': np.concatenate([pos, aa, grip])}


def fingerprint(data):
    # This binds user-facing preprocessing, not the host's private trial identity.
    fields = [data['observation/image'], data['observation/wrist_image'],
              data['observation/state'].astype('<f4', copy=False)]
    return files.digest([data['prompt'], *[hashlib.sha256(x.tobytes()).hexdigest() for x in fields]])


def source_record(path):
    doc = json.loads(path.read_bytes())
    check(files.digest(doc) == SOURCES, 'unrecognized source manifest')
    return doc


def verify_code():
    for name, digest in CODE.items():
        path = HERE/name
        check(path.resolve(strict=True) == path and
              hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest() == digest, 'worker code changed')
    for mod in (files, integrity):
        check(Path(mod.__file__).resolve() == HERE/(mod.__name__ + '.py'), 'helper shadowed')


def verify_checkpoint(root, doc):
    check(CHECKPOINT is not None and files.digest(doc) == SOURCES, 'unverified snapshot')
    actual = files.tree(root, '')
    objects = {row['path']: row for row in doc['objects']}
    check(len(actual) == 14 and {p.relative_to(root).as_posix() for p in actual} == set(objects), 'object set')
    proof = []
    for name, row in sorted(objects.items()):
        path = root/name
        check(path.stat().st_size == row['size'], 'object length')
        digest = files.sha(path)
        check(row.get('sha256', digest) == digest, 'checkpoint metadata changed')
        proof.append(dict(path=name, size=row['size'], sha256=digest))
    check(files.digest(proof) == CHECKPOINT, 'different checkpoint payload')
    return proof


def processor_factory(folder, doc):
    """Use five verified files, not a network-enabled AutoProcessor or a mutable cache."""
    check(files.digest(doc) == SOURCES and __debug__, 'unrecognized processor')
    blobs = {}
    for k, digest in doc['fast'].items():
        path = folder/k
        check(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size < 1 << 20, 'codec file')
        blobs[k] = path.read_bytes()
        check(hashlib.sha256(blobs[k]).hexdigest() == digest, 'codec changed')
    from transformers import PreTrainedTokenizerFast
    from tokenizers import Tokenizer
    space = {'__name__': 'offline_fast'}
    exec(compile(blobs['processing_action_tokenizer.py'], '<pinned-fast>', 'exec', dont_inherit=True), space)
    cfg = json.loads(blobs['processor_config.json'])
    clean = json.loads(blobs['tokenizer_config.json'])['clean_up_tokenization_spaces']

    def create(path, **kwargs):
        check(path == doc['fast_repo'] and kwargs == {'trust_remote_code': True}, 'unexpected processor')
        bpe = PreTrainedTokenizerFast(tokenizer_object=Tokenizer.from_str(blobs['tokenizer.json'].decode()),
                                      clean_up_tokenization_spaces=clean)
        return space['UniversalActionProcessor'](bpe, **{k: cfg[k] for k in
                   ('scale', 'min_token', 'vocab_size', 'action_dim', 'time_horizon')})
    return create


def load():
    check(__debug__ and sys.flags.dont_write_bytecode and CHECKPOINT is not None, 'unverified or optimized worker')
    check(os.environ.get('HF_HUB_OFFLINE') == os.environ.get('TRANSFORMERS_OFFLINE') == '1' and
          os.environ.get('XLA_FLAGS') == '--xla_gpu_autotune_level=0', 'offline deterministic worker required')
    verify_code()
    source, root, pal, codec, manifest = [Path(os.environ['VLA_FAST_' + name]) for name in
                                          ('SOURCE', 'CHECKPOINT', 'TOKENIZER', 'CODEC', 'MANIFEST')]
    doc = source_record(manifest)
    check(files.sha(pal) == doc['paligemma'], 'different base tokenizer')
    roots = (source/'src/openpi', source/'packages/openpi-client/src')
    code = {p.relative_to(source).as_posix(): files.sha(p) for d in roots for p in files.tree(d, '.py')}
    check(len(code) == 68 and files.digest(code) == doc['openpi_python'], 'different OpenPI source')
    verify_checkpoint(root, doc)
    check(not any(k.split('.')[0] in ('openpi', 'openpi_client') for k in sys.modules), 'preloaded SDK')
    sys.path[:0] = [str(source/'src'), str(source/'packages/openpi-client/src')]
    import jax
    import jax.numpy as jnp
    check(len(jax.devices()) == 1 and jax.devices()[0].platform == 'gpu', 'one admitted GPU required')
    with patch.object(datetime, 'UTC', datetime.timezone.utc, create=True):
        from openpi.shared import download
        from openpi.training import config, checkpoints
        from openpi.policies import policy
        from openpi.models import model, tokenizer
        from openpi import transforms as tf
    files.sources(source, code)
    cfg = config.get_config('pi0_fast_libero')
    check(cfg.name == 'pi0_fast_libero' and cfg.model.model_type == model.ModelType.PI0_FAST
          and cfg.model.action_dim == 7 and cfg.model.action_horizon == 10 and cfg.model.max_token_len == 180
          and cfg.data.extra_delta_transform is True and cfg.data.repo_id == 'physical-intelligence/libero',
          'unexpected policy config')
    with files.local_only(download, cfg, root, pal), patch.object(
            tokenizer.AutoProcessor, 'from_pretrained', processor_factory(codec, doc)):
        data = cfg.data.create(cfg.assets_dirs, cfg.model)
        check(data.asset_id == 'physical-intelligence/libero', 'incorrect normalization')
        stats = checkpoints.load_norm_stats(root/'assets', data.asset_id)
        decode, = data.model_transforms.outputs
        check(isinstance(decode, tf.ExtractFASTActions) and isinstance(decode.tokenizer, tokenizer.FASTTokenizer),
              'incorrect output transform')
        audit = integrity.ObservedDecoder(decode.tokenizer)
        watched = dataclasses.replace(decode, tokenizer=audit)
        params = model.restore_params(root/'params', dtype=jnp.bfloat16)
        network = cfg.model.load(params)
        actor = policy.Policy(network, metadata=cfg.policy_metadata, transforms=[
            tf.InjectDefaultPrompt(None), *data.data_transforms.inputs,
            tf.Normalize(stats, use_quantiles=False), *data.model_transforms.inputs],
            output_transforms=[watched, tf.Unnormalize(stats, use_quantiles=False), *data.data_transforms.outputs])
    files.sources(source, code)
    return actor, jax.random.key, audit


class Policy:
    """The host queues ten ticks. Each proposal gets one durable, private side record."""
    def __init__(self):
        self.path = Path(os.environ['VLA_FAST_AUDIT'])
        check(self.path.is_absolute() and self.path.parent.resolve(strict=True) == self.path.parent
              and not self.path.is_relative_to(HERE.parent) and not os.path.lexists(self.path), 'new private journal')
        self.episode, self.index, self.ready = -1, 0, False
        self.write('xb', dict(interface=INTERFACE))
        self.actor, self.key, self.audit = load()

    def write(self, mode, record):
        check(self.path.resolve() == self.path, 'journal path changed')
        with self.path.open('xb' if mode == 'xb' else 'r+b') as out:
            current = os.fstat(out.fileno())
            if mode == 'xb':
                self.initial = current
            else:
                check(os.path.samestat(self.initial, current) and out.seek(0, 2) == self.offset,
                      'journal replaced or truncated')
            out.write(json.dumps(record, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n')
            out.flush()
            os.fsync(out.fileno())
            self.offset = out.tell()

    def reset(self):
        check(self.episode == -1 or self.ready, 'aborted service')
        self.ready = False
        self.actor._rng = self.key(SEED)
        self.episode += 1
        self.index = 0
        self.write('ab', dict(reset=self.episode, seed=SEED))
        self.ready = True

    def predict(self, obs):
        check(self.ready, 'reset required')
        self.ready = False
        data = observation(obs)
        key = dict(episode=self.episode, index=self.index, input=fingerprint(data))
        self.write('ab', dict(attempt=key))
        result = self.actor.infer(data)
        sent, event = self.audit.finish(result['actions'])
        self.write('ab', dict(receipt=key, event=event))
        self.index += 1
        self.ready = True
        return sent
