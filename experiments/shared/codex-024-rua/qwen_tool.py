"""Local, stateless Qwen3-VL tool caller. This process never imports the simulator."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import socket
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vla-diag-multimodel-and-pace'))
from expansion_contract import verify_snapshot

PROMPT = """You control a parallel-jaw tabletop robot. Images: external view, then wrist.
Choose ONE next tool call. Use the live observations and previous call feedback.
Return exactly MOVE dx dy dz yaw grip or STOP. No extra words or punctuation.
dx dy dz are signed INTEGER relative displacements in world centimeters from -15 to 15.
+X points away from the robot base, +Y left, +Z up. Use negative dz to descend.
yaw is a relative INTEGER rotation around world Z in degrees from -45 to 45.
grip must be OPEN or CLOSE. Maintain CLOSE while carrying. Each move lasts up to 20 ticks.
Approach from above with open fingers, descend, close, lift, transport, lower and release.
Move toward the requested object before closing. Do not close in empty space.
Format example for an approach: MOVE 5 -2 -8 0 OPEN
STOP only when finished."""
FIELDS = {'instruction', 'position_m', 'xyzw', 'fingers_m', 'remaining_ticks', 'previous'}


def main(fd, checkpoint):
    revision = verify_snapshot(checkpoint, 'qwen')
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

    if torch.cuda.device_count() != 1:
        raise RuntimeError('Require one visible GPU')
    processor = AutoProcessor.from_pretrained(checkpoint, local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        checkpoint, local_files_only=True, use_safetensors=True, dtype=torch.bfloat16,
        attn_implementation='sdpa').to('cuda:0').eval()

    @torch.inference_mode()
    def decide(state, rgb):
        if set(state) != FIELDS:
            raise ValueError('Unexpected agent inputs')
        torch.cuda.synchronize()
        start = time.perf_counter_ns()
        images = [Image.fromarray(x) for x in rgb]
        content = [{'type': 'image'} for _ in images]
        content.append({'type': 'text', 'text': PROMPT + '\n' + json.dumps(state, sort_keys=True)})
        text = processor.apply_chat_template([{'role': 'user', 'content': content}],
                                             tokenize=False, add_generation_prompt=True)
        batch = processor(text=[text], images=images, return_tensors='pt').to('cuda:0')
        out = model.generate(**batch, max_new_tokens=32, do_sample=False, num_beams=1)
        new = out[0, batch.input_ids.shape[1]:]
        reply = processor.decode(new, skip_special_tokens=True).strip()
        torch.cuda.synchronize()
        elapsed = (time.perf_counter_ns() - start) / 1e6
        if {'libero', 'mujoco', 'robosuite'}.intersection(sys.modules):
            raise RuntimeError('Simulator module in VLM')
        return {'text': reply, 'tokens': len(new), 'infer_ms': elapsed}

    warm = dict(instruction='lift the block', position_m=[0, 0, .3], xyzw=[1, 0, 0, 0],
                fingers_m=[.04, -.04], remaining_ticks=100, previous=None)
    for _ in range(2):
        decide(warm, np.full((2, 256, 256, 3), 128, dtype=np.uint8))
    with socket.socket(fileno=fd) as channel, channel.makefile('rwb') as io:
        def send(obj):
            io.write(json.dumps(obj, allow_nan=False).encode() + b'\n')
            io.flush()
        send(dict(revision=revision, torch=torch.__version__, transformers=transformers.__version__,
                  gpu=torch.cuda.get_device_name(), precision='bf16', greedy=True, max_new_tokens=32,
                  prompt_sha256=hashlib.sha256(PROMPT.encode()).hexdigest(), simulator_imported=False))
        while line := io.readline():
            state = json.loads(line)
            rgb = np.frombuffer(io.read(2 * 256 * 256 * 3), dtype=np.uint8).reshape(2, 256, 256, 3)
            send(decide(state, rgb))


if __name__ == '__main__':
    main(int(sys.argv[1]), sys.argv[2])
