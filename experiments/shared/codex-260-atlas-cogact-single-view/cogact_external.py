"""Single-camera DB-CogACT policy for the public vla_diag_worker protocol.

A trusted offline runtime supplies the pinned checkpoint and Dexbotic source.
This module knows nothing about Atlas tasks, hosts, grants, or simulators.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import random
import sys
from unittest.mock import patch

import numpy as np

INTERFACE = dict(name='DB-CogACT-LIBERO-external', horizon=16, wrist=False, uses_proprio=False,
                 uses_language=True, revision='0f028af0d1e4c9490ebf74d5ad48277618806d613e8f896817c8342a65a4f6b5')
SOURCE = '7d80b88ec257cf505f7544d2881c7f877f8d512c0d4a6cf41b944aebf467082e'
SEED = 60500
CAM = 'agentview_image'
FILES = ('config.json', 'added_tokens.json', 'merges.txt', 'vocab.json', 'norm_stats.json',
         'model.safetensors.index.json', 'special_tokens_map.json', 'tokenizer.json', 'tokenizer_config.json',
         *(f'model-{i:05d}-of-00004.safetensors' for i in range(1, 5)))


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def pin(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def sha(file):
    need(file.resolve(strict=True) == file and file.is_file(), 'unexpected path or link')
    h = hashlib.sha256()
    with file.open('rb') as stream:
        for block in iter(lambda: stream.read(4 << 20), b''):
            h.update(block)
    return h.hexdigest()


def assets(root, source):
    """Check all inference files, not a checkpoint alias or just the index."""
    for p in (root, source):
        need(p.is_absolute() and p.resolve(strict=True) == p and p.is_dir(), 'absolute real roots required')
    files = {k: [(root/k).stat().st_size, sha(root/k)] for k in FILES}
    need(pin(files) == INTERFACE['revision'], 'checkpoint or preprocessing files changed')
    paths = [source/'dexbotic/constants.py', source/'dexbotic/exp/utils.py']
    for rel in ('model', 'tokenization', 'config'):
        paths.extend((source/'dexbotic'/rel).rglob('*.py'))
    code = {p.relative_to(source).as_posix(): sha(p) for p in paths}
    need(len(code) == 82 and pin(code) == SOURCE, 'Dexbotic source changed')
    return files, code


def observation(obs):
    need(type(obs) is dict and set(obs) == {'instruction', CAM}, 'unexpected policy channel')
    text, im = obs['instruction'], obs[CAM]
    need(type(text) is str and text.strip() and '<image>' not in text, 'invalid language')
    need(type(im) is np.ndarray and im.dtype == np.uint8 and im.shape == (256, 256, 3), 'expected raw HWC RGB')
    # The host sends the unrotated render. Match the baseline's train-time rotation exactly once.
    return text, np.ascontiguousarray(im[::-1, ::-1])


def commands(denormalized):
    """Upstream inference_action has *already* undone the default normalization."""
    raw = np.asarray(denormalized)
    need(raw.shape == (16, 7) and raw.dtype.kind == 'f' and np.isfinite(raw).all(), 'bad model block')
    need(np.abs(raw[:, 6]).max() <= 1, 'invalid signed gripper')
    with np.errstate(over='ignore'):
        out = np.array(raw, dtype=np.float32, order='C', copy=True)
    need(np.isfinite(out).all(), 'float32 overflow')
    np.clip(out[:, :6], -1., 1., out=out[:, :6])
    return out


def load_model(root, source, code):
    import torch
    from transformers import AutoTokenizer, CLIPImageProcessor, CLIPVisionConfig, CLIPVisionModel, Qwen2Config
    need(torch.cuda.device_count() == 1 and torch.cuda.is_bf16_supported(), 'expected one BF16 GPU')
    need(not any(n.split('.')[0] == 'dexbotic' for n in sys.modules), 'preloaded backend')
    sys.path.insert(0, str(source))
    from dexbotic.model.cogact.cogact_arch import CogActConfig, CogACTForCausalLM
    from dexbotic.model.modules.mm_vision.clip.clip_encoder import CLIPVisionTower
    from dexbotic.constants import DEFAULT_IMAGE_TOKEN, IMAGE_TOKEN_INDEX
    from dexbotic.tokenization.conversation import conv_templates
    from dexbotic.tokenization.tokenization import tokenizer_image_token

    for name, mod in tuple(sys.modules.items()):
        if name.startswith('dexbotic.') and getattr(mod, '__file__', None):
            file = Path(mod.__file__)
            need(file.relative_to(source).as_posix() in code, 'unregistered Dexbotic import')
    raw = json.loads((root/'config.json').read_bytes())
    need((raw['model_type'], raw['chunk_size'], raw['action_dim'], raw['mm_vision_tower'], raw['chat_template']) ==
         ('dexbotic_cogact', 16, 7, 'openai/clip-vit-large-patch14-336', 'dexbotic'), 'wrong architecture')
    stats = json.loads((root/'norm_stats.json').read_bytes())['default']
    need(len(stats['min']) == len(stats['max']) == 7 and stats['min'][-1] < 0 < stats['max'][-1], 'non-native gripper')
    cfg = CogActConfig.from_dict(raw)
    keys = Qwen2Config().to_dict()
    cfg.llm_config = Qwen2Config(**{k: v for k,v in raw.items() if k != 'model_type' and k in keys})
    cfg.llm_config._attn_implementation = 'sdpa'
    cfg.init_llm_weights = False

    # Same architecture as the in-repo Dexbotic adapter; both backbones are in the four shards.
    def clip_config(name):
        need(name == raw['mm_vision_tower'], 'unexpected backbone')
        return CLIPVisionConfig(hidden_size=1024, intermediate_size=4096, num_hidden_layers=24,
                                num_attention_heads=16, image_size=336, patch_size=14, projection_dim=768,
                                hidden_act='quick_gelu', layer_norm_eps=1e-5)

    def local_vision(tower):
        if not tower._meta_initialized:
            tower.vision_tower = CLIPVisionModel(clip_config(tower.vision_tower_name))
        tower.image_processor = CLIPImageProcessor(size={'shortest_edge': 336}, crop_size={'height': 336, 'width': 336})
        tower.vision_tower.requires_grad_(False)
        tower.is_loaded = True

    # Some loader versions construct on meta. Supply configuration only in that branch;
    # never reinitialize the trained vision parameters after loading the state dict.
    with (patch.object(CLIPVisionTower, 'load_model', local_vision),
          patch.object(CLIPVisionConfig, 'from_pretrained', side_effect=clip_config)):
        model, info = CogACTForCausalLM.from_pretrained(str(root), config=cfg, torch_dtype=torch.bfloat16,
            low_cpu_mem_usage=True, device_map={'': 'cuda:0'}, local_files_only=True, use_safetensors=True,
            output_loading_info=True)
    for k in ('missing_keys', 'unexpected_keys', 'mismatched_keys', 'error_msgs'):
        need(not info.get(k), 'incomplete model: ' + k)
    tower = model.model.mm_vision_module
    if not tower.is_loaded:
        need(tower._meta_initialized, 'missing vision tower')
        local_vision(tower)
    need(all(not p.is_meta and p.device.type == 'cuda' for p in model.parameters()), 'incomplete device placement')
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained(str(root), local_files_only=True, use_fast=False)

    def infer(text, rgb):
        from PIL import Image
        conv = conv_templates['dexbotic'].copy()
        conv.append_message(conv.roles[0], DEFAULT_IMAGE_TOKEN + '\n' + text)
        conv.append_message(conv.roles[1], ' ')
        ids = tokenizer_image_token(conv.get_prompt(), tokenizer, IMAGE_TOKEN_INDEX, return_tensors='pt')
        tokens = ids.unsqueeze(0).to(model.device)
        images = model.process_images([Image.fromarray(rgb)]).to(device=model.device, dtype=model.dtype)
        with torch.inference_mode():
            return model.inference_action(tokens, images, {'cfg_scale': 1.5, 'num_ddim_steps': 10, 'action_norms': stats})
    return infer


class Policy:
    def __init__(self):
        need(all(os.environ.get(k) == '1' for k in ('HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE')), 'offline only')
        root, src = (Path(os.environ[k]) for k in ('DB_COGACT_LIBERO', 'DB_COGACT_SOURCE'))
        _, code = assets(root, src)
        self.infer = load_model(root, src, code)
        self.ready = False

    def reset(self):
        import torch
        random.seed(SEED)
        np.random.seed(SEED)
        torch.manual_seed(SEED)
        torch.cuda.manual_seed_all(SEED)
        self.ready = True

    def predict(self, obs):
        need(self.ready, 'reset required')
        return commands(self.infer(*observation(obs)))
