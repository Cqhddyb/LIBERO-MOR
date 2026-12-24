"""Fixed SmolVLA backbone. The only model change is one prefix attention boundary."""
from __future__ import annotations

import importlib.metadata
from pathlib import Path
import random
from types import MethodType

import numpy as np

from dev_corpus import digest_file
from dev_home import require
from smolvla_external import INTERFACE

BACKBONE = {
    'model.safetensors': INTERFACE['revision'],
    'config.json': '44ad85cc2dd848a2bfa57fbc827bf28947dd0b9fe77f2676ff69c688bc259084',
    'policy_preprocessor.json': '7beef33479fc22c9a45670154b3c7b909fb6d51dac3cd6db6f23376638b4ac11',
    'policy_postprocessor.json': '3b51f092c70c710ce0213ee1b63bf51b4878ec67828dd2d67daf9ef51081a41a',
    'policy_preprocessor_step_5_normalizer_processor.safetensors':
        'b0cdde6e8a6f49a8e19eefb376728e47c09d3b3cc20ce3a97c45619fe7a732d9',
    'policy_postprocessor_step_0_unnormalizer_processor.safetensors':
        'b0cdde6e8a6f49a8e19eefb376728e47c09d3b3cc20ce3a97c45619fe7a732d9',
}
IMPLEMENTATION = {
    'modeling_smolvla.py': '3bdbaeecbd0dd3908d08507c13ed3517e63d2a653555322e2428066efb77b5f4',
    'configuration_smolvla.py': '6c55f3dea30a3c9571ecaa3dccf599dab9240a6eaa658b3fbc507273778b49aa',
    'smolvlm_with_expert.py': 'b70356145870c7da1e92a2195ee4626f7e9f9387576c6bed5ba2bfefae2a38d9',
}


def seed_all(seed):
    import torch
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def load(base):
    import torch
    from lerobot.configs.policies import PreTrainedConfig
    from lerobot.policies.factory import make_pre_post_processors
    from lerobot.policies.smolvla import modeling_smolvla as sm
    require(__debug__ and importlib.metadata.version('lerobot') == '0.4.4', 'Implementation version')
    require(torch.cuda.device_count() == 1 and '5090' in torch.cuda.get_device_name(), 'Dedicated RTX 5090')
    for root, digests in [(base, BACKBONE), (Path(sm.__file__).parent, IMPLEMENTATION)]:
        for name, pin in digests.items():
            require(digest_file(root/name) == pin, 'Input changed: ' + name)
    cfg = PreTrainedConfig.from_pretrained(str(base))
    cfg.load_vlm_weights = False
    require(cfg.n_action_steps == 10 and cfg.chunk_size == 50 and cfg.num_steps == 10 and
            cfg.n_obs_steps == 1 and cfg.prefix_length == 0 and cfg.tokenizer_max_length == 48 and
            not cfg.add_image_special_tokens and cfg.empty_cameras == 0, 'Prefix format')
    policy = sm.SmolVLAPolicy.from_pretrained(str(base), config=cfg).to('cuda:0')
    pre, post = make_pre_post_processors(policy_cfg=policy.config, pretrained_path=str(base))
    require(counts(policy) == (450046176, 402737376), 'Parameter budget')
    return policy, pre, post


def counts(policy):
    return (sum(p.numel() for p in policy.parameters()),
            sum(p.numel() for p in policy.parameters() if p.requires_grad))


def route_flags(original, lang_len, arch):
    """The last token is state. Language and all vision tokens precede it."""
    require(arch in ('A0','A1') and lang_len == 48 and original.shape[1] > lang_len + 1, 'Routing scope')
    updated = original.clone()
    updated[:, -lang_len-1] = arch == 'A1'
    return updated


def install(policy, arch):
    # Shared path for training and cached-prefix inference. Neither view, token IDs,
    # state, action queries, position IDs nor padding change. No added parameters.
    from lerobot.policies.smolvla.modeling_smolvla import VLAFlowMatching
    require(arch in ('A0', 'A1') and type(policy.model) is VLAFlowMatching, 'Expected uncompiled model')
    def embed(self, images, img_masks, lang_tokens, lang_masks, state=None):
        emb, pad, flags = VLAFlowMatching.embed_prefix(self, images, img_masks, lang_tokens, lang_masks, state)
        return emb, pad, route_flags(flags, lang_tokens.shape[1], arch)
    policy.model.embed_prefix = MethodType(embed, policy.model)


def sdpa(policy):
    """Same dense attention implementation and tensors for both routes."""
    from torch.nn.functional import scaled_dot_product_attention
    def attend(self, attention_mask, batch_size, head_dim, query_states, key_states, value_states):
        groups = query_states.shape[2] // key_states.shape[2]
        q, k, v = (x.transpose(1, 2) for x in (query_states, key_states, value_states))
        if groups > 1:
            k = k.repeat_interleave(groups, dim=1)
            v = v.repeat_interleave(groups, dim=1)
        out = scaled_dot_product_attention(q.to(v.dtype), k.to(v.dtype), v, attn_mask=attention_mask[:,None])
        return out.transpose(1, 2).reshape(batch_size, -1, query_states.shape[2] * head_dim)
    module = policy.model.vlm_with_expert
    module.eager_attention_forward = MethodType(attend, module)
