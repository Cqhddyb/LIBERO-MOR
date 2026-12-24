"""Zero optimizer steps. Verify the exact changed edges at training and cached inference."""
from __future__ import annotations

import argparse
from pathlib import Path

from dev_home import require
from factor_data import Dataset, tensor_id, write
from factor_model import counts, install, load, sdpa, seed_all
from factor_spec import MICRO, SEEDS, batch_schedule


def mask_check(policy, batch):
    import torch
    from lerobot.policies.smolvla import modeling_smolvla as sm
    images, img_masks = policy.prepare_images(batch)
    state = policy.prepare_state(batch)
    tokens, lang = batch[sm.OBS_LANGUAGE_TOKENS], batch[sm.OBS_LANGUAGE_ATTENTION_MASK]
    require(len(images) == 2 and tokens.shape[1] == 48 and bool(lang[:,0].all()), 'Unexpected tokens')
    for a, b in zip(tokens[::2], tokens[1::2]):
        require(not torch.equal(a, b), 'Request pair token collision')
    args = (images, img_masks, tokens, lang, state)
    model = policy.model
    emb, pad, flags = model.embed_prefix(*args)
    first = flags.shape[1] - tokens.shape[1] - 1
    require(first > 0 and bool(pad[:,:first].all()) and bool((pad[:,first:-1] == lang).all()) and
            bool(flags[:,-1].all()) and not bool(flags[:,:-1].any()), 'Expected shared native prefix')
    _, suffix_pad, suffix_flags = model.embed_suffix(policy.prepare_action(batch), torch.ones(len(pad), device='cuda'))
    def masks(bits):
        return [sm.make_att_2d_masks(pad, bits),
                sm.make_att_2d_masks(torch.cat([pad, suffix_pad], dim=1), torch.cat([bits, suffix_flags], dim=1))]
    original = masks(flags)
    removed = None
    for route in ('A0','A1'):
        install(policy, route)
        e, p, bits = model.embed_prefix(*args)
        require(torch.equal(e, emb) and torch.equal(p, pad), 'Changed token embeddings or padding')
        for old, new in zip(original, masks(bits)):
            wanted = old.clone()
            if route == 'A1':
                wanted[:, :first, first:first+48] = False
                n = int((old & ~new).sum().item())
                require(n == int(lang.sum().item())*first > 0 and removed in (None,n), 'Changed edge count')
                removed = n
            require(torch.equal(wanted, new), 'Non-target edge change')
    return dict(vision_tokens=first, padded_language_tokens=48, valid_language_tokens=int(lang.sum().item()),
                batch=len(pad), removed_edges=removed, matching_embeddings=True, reverse_route_preserved=True)


def gate(args):
    import torch
    seed_all(SEEDS[0])
    ds = Dataset(args.root, args.report, 'D0', args.pin)
    policy, pre, _ = load(args.base)
    sdpa(policy)
    spec = next(batch_schedule(SEEDS[0]))
    batch = ds.batch(spec, pre)
    require(len(spec) == MICRO, 'Batch size')
    policy.eval()
    with torch.no_grad():
        noise = policy.model.sample_noise((MICRO, 50, 32), 'cuda')
        def predict():
            policy.reset()
            a = policy.predict_action_chunk(dict(batch), noise=noise.clone())
            require(bool(torch.isfinite(a).all()), 'Invalid action')
            return a
        native = predict()
        mask = mask_check(policy, batch)
        install(policy, 'A0')
        a0 = predict()
        install(policy, 'A1')
        a1 = predict()
        require(torch.equal(a0, native) and not torch.equal(a1, a0), 'Mask change not isolated')
    gradients = {}
    for arch in ('A0','A1'):
        policy.train()
        policy.zero_grad(set_to_none=True)
        seed_all(SEEDS[0])
        install(policy, arch)
        with torch.amp.autocast('cuda', dtype=torch.bfloat16):
            loss, _ = policy.forward(dict(batch))
        loss.backward()
        grad = torch.nn.utils.clip_grad_norm_(policy.parameters(), 10., error_if_nonfinite=True)
        require(float(grad) > 0 and bool(torch.isfinite(loss)), 'No training signal')
        gradients[arch] = dict(loss=float(loss.detach()), gradient_norm=float(grad))
    result = dict(schema='dev-route-gate-v1', corpus=args.pin, seed=SEEDS[0], mask=mask,
                  parameter_counts=counts(policy), native_matches_A0=True, gradient_checks=gradients,
                  output_sha256=[tensor_id(x) for x in (native, a0, a1)], optimizer_steps=0,
                  peak_allocated=int(torch.cuda.max_memory_allocated()), validation_evaluated=False)
    write(args.out, result)
    print(result)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('base', 'root', 'report', 'out'):
        ap.add_argument('--'+key, type=Path, required=True)
    ap.add_argument('--pin', required=True)
    gate(ap.parse_args())
