"""Exercise the supervisor with a real CUDA child and a private hold file."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import standby


HERE = Path(__file__).resolve().parent


def worker(root):
    from check import train

    def request_pause(step, stop):
        if step != 10:
            return
        (root / 'HOLD').touch(exist_ok=False)
        end = time.monotonic() + 30
        while not stop.requested:
            if time.monotonic() >= end:
                raise TimeoutError('no response to hold')
            time.sleep(.05)

    return train(root / 'states', 'cuda', None, on_step=request_pause)


def exercise(gpu, root):
    hold = root / 'HOLD'
    children, idle_counts, idle_readings = [], [], []
    deadline = time.monotonic() + 150
    streak = 0

    def probe(pid):
        nonlocal streak
        clear = standby.available(gpu, hold, pid)
        if pid is None:
            if hold.exists():
                assert not clear and len(children) == 1 and children[0].returncode == 75
                assert standby.available(gpu, root / 'no_hold')
                memory = int(subprocess.check_output(['nvidia-smi', '-i', gpu, '--query-gpu=memory.used',
                                                       '--format=csv,noheader,nounits'], text=True))
                assert memory <= 256
                idle_readings.append(memory)
                if len(idle_readings) == 3:
                    hold.unlink()
            streak = streak + 1 if clear else 0
        return clear

    def start():
        nonlocal streak
        assert streak == 3 and len(children) < 2 and not hold.exists()
        idle_counts.append(streak)
        streak = 0
        cmd = [sys.executable, '-B', str(Path(__file__).resolve()), '--worker', str(root)]
        env = dict(os.environ, CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=gpu,
                   CUBLAS_WORKSPACE_CONFIG=':4096:8')
        with (root / 'worker.log').open('a') as out:
            child = subprocess.Popen(cmd, env=env, stdout=out, start_new_session=True)
        children.append(child)
        return child

    code = standby.supervise(probe, start, lambda: time.monotonic() >= deadline,
                             interval=1, check=.5, cooldown=1)
    assert code == 0, code
    starts = [int(line.split()[1]) for line in (root / 'worker.log').read_text().splitlines()
              if line.startswith('start ')]
    assert starts == [0, 10] and len(idle_readings) == 3
    assert [c.returncode for c in children] == [75, 0]
    from check import config, writer
    with writer(root / 'states', config('cuda')) as store:
        final = store.load()
    base = json.loads((HERE / 'result.json').read_bytes())
    match = {k: base[k] == final['state']['cursor'][k] for k in ('samples', 'losses')}
    assert final['step'] == base['control_steps'] == 24 and all(match.values())
    return dict(worker_starts=starts, worker_exits=[c.returncode for c in children],
                consecutive_idle_before_start=idle_counts, held_memory_mib=idle_readings,
                no_compute_processes_while_held=True, final_step=final['step'], equal=match,
                config=config('cuda'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--gpu')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--worker', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('assertions required')
    if args.worker:
        raise SystemExit(worker(args.worker))
    if not args.gpu or not args.output or args.output.exists():
        parser.error('choose a GPU and a new output file')
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        result = exercise(args.gpu, Path(tmp))
        print(result)
        with args.output.open('x', encoding='utf-8') as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write('\n')
