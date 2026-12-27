"""Offline data-only 8B server. Neither a simulator nor an external model API."""
from contextlib import redirect_stdout
from pathlib import Path
import os
import sys
import time

HERE = Path(__file__).resolve().parent
for sibling in ('codex-030-benchmark-execution', 'codex-031-atlas'):
    sys.path.insert(0, str(HERE.parent / sibling))
import agent_protocol as wire
from route_worker import verify_8b


def serve(checkpoint, channel):
    wire.require(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('HF_HUB_OFFLINE') == '1')
    pin = verify_8b(checkpoint)
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    wire.require(torch.cuda.device_count() == 0 and 0 < torch.get_num_threads() <= 8)
    processor = AutoProcessor.from_pretrained(checkpoint, local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        checkpoint, local_files_only=True, use_safetensors=True, dtype=torch.bfloat16,
        attn_implementation='sdpa').eval()
    wire.require(model.device.type == 'cpu' and model.dtype == torch.bfloat16)

    @torch.inference_mode()
    def decide(packet):
        stage, prompt, views = wire.unpack(packet)
        start = time.perf_counter_ns()
        content = [{'type':'image'}, {'type':'image'}, {'type':'text', 'text':prompt}]
        template = processor.apply_chat_template([{'role':'user', 'content':content}],
                                                  tokenize=False, add_generation_prompt=True)
        batch = processor(text=[template], images=[Image.fromarray(x) for x in views], return_tensors='pt')
        output = model.generate(**batch, max_new_tokens=12, do_sample=False, num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0, n:]
        answer = processor.decode(suffix, skip_special_tokens=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        wire.require(not {'mujoco', 'libero', 'robosuite', 'pose_controls'}.intersection(sys.modules))
        reply = dict(query=wire.digest(packet), choice=wire.parse(stage, answer), tokens=len(suffix),
                     response=wire.digest(wire.encode([suffix.tolist(), answer])), ms=elapsed)
        wire.check(stage, reply)
        return dict(reply=reply, input_tokens=n, prompt=wire.digest(prompt.encode()))

    def send(value):
        channel.write(wire.encode(value) + b'\n')
        channel.flush()

    for _ in range(2):
        decide(wire.synthetic(0))
    checks = [decide(wire.synthetic(2)) for _ in range(2)]
    wire.require(all(checks[0]['reply'][k] == checks[1]['reply'][k] for k in ('choice','response','tokens')))
    send(dict(pin=pin, prompts=wire.instructions_pin(), torch=torch.__version__, transformers=transformers.__version__,
              max_new_tokens=12, device='cpu', threads=torch.get_num_threads(), dtype='bfloat16', decoder='greedy_sdpa',
              warmups=2, checks=checks, code=wire.digest(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))))
    while line := sys.stdin.buffer.readline(526001):
        wire.require(line.endswith(b'\n'))
        send(decide(line[:-1]))


if __name__ == '__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1], channel)
