"""Run one preflighted 8B arm in a dedicated, already locked CUDA process."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from prefix_inputs import BASE, COLLECTION, INDEX, digest, require

# Prefix labels are output identities; the original CLI uses the historical names.
ARMS = {
    'prefix_drop_6p25': (14, 0, 1),
    'prefix_drop_12p5': (13, 0, 2),
    'prefix_swap_e1_6p25': (14, 1, 0),
    'prefix_joint_swap_drop_12p5': (13, 1, 1),
}


def main():
    p = argparse.ArgumentParser()
    for key in ('cache', 'base', 'original', 'inputs', 'work'):
        p.add_argument('--' + key, type=Path, required=True)
    p.add_argument('--arm', choices=ARMS, required=True)
    p.add_argument('--resume', action='store_true')
    a = p.parse_args()
    require(os.environ.get('CUDA_VISIBLE_DEVICES', '').isdigit(), 'single locked GPU required')
    require(digest(a.inputs) == '3f1ff83db3b6bd6499f69e40e5368272900722e30446b842003f2ecd24dc04a4', 'preflight pin')
    report = json.loads(a.inputs.read_bytes())
    require(report['base_sha256'] == BASE == digest(a.base / 'model.safetensors'), 'base')
    summary = a.original / 'bootstrap_collection_summary.json'
    require(report['collection_sha256'] == COLLECTION == digest(summary), 'collection')
    require(report['index_sha256'] == INDEX and report['eligible_prefix_frames'] == 4995, 'index')
    require(set(report['allowed_payload_sha256']) == {'image', 'image2', 'states', 'actions'}, 'mmap')
    clean, swap, drop = ARMS[a.arm]
    specs = []
    for name, count in [('P_onmanifold_swap_e1', swap), ('P_onmanifold_drop_recov', drop)]:
        pool = a.original / 'demos' / name
        expected = json.loads(summary.read_bytes())['pools'][name]['manifest_sha256']
        require(digest(pool / 'manifest.json') == expected == report['pools'][name]['manifest_sha256'], name)
        if count:
            specs.append(f'{pool}:{count}')
    output = a.work / 'checkpoints' / a.arm
    if a.resume:
        require((output / 'resume_state.pt').is_file(), 'resume checkpoint')
    else:
        output.mkdir(parents=True, exist_ok=False)
    trainer = Path(__file__).resolve().parents[1] / 'stage8-smolvla-onmanifold-bootstrap/train_onmanifold_bootstrap.py'
    cmd = [sys.executable, str(trainer), '--arm', a.arm.replace('prefix_', 'onmanifold_'),
           '--base-checkpoint', str(a.base), '--mmap-cache-dir', str(a.cache),
           '--repair-specs', *specs, '--clean-micro-batch', str(clean), '--dev-anchor-micro-batch', '1',
           '--dev-prefix-frames', '37', '--output-dir', str(output), '--steps', '2000',
           '--global-batch-size', '64', '--seed', '60500', '--num-workers', '4', '--save-mid-step', '1000',
           '--peak-lr', '1.5e-5', '--min-lr', '1.5e-6', '--warmup-steps', '200']
    if a.resume:
        cmd.append('--resume')
    # Exec keeps the process identity, lock fd and SIGTERM handling of the trainer.
    os.execv(sys.executable, cmd)


if __name__ == '__main__':
    main()
