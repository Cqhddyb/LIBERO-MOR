"""Low-priority one-GPU worker supervisor. The waiting process never imports CUDA."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import time

# Also allow simulating Linux child exit statuses on Windows.
KILLED = -getattr(signal, 'SIGKILL', 9)


def available(gpu, hold, pid=None):
    """This probe never allocates GPU memory. Unknown availability means wait."""
    if hold.exists():
        return False

    def query(option):
        return subprocess.check_output(['nvidia-smi', '-i', gpu, option,
                                        '--format=csv,noheader,nounits'], timeout=5,
                                       text=True, stderr=subprocess.DEVNULL).strip()
    try:
        used, busy = map(int, query('--query-gpu=memory.used,utilization.gpu').split(','))
        users = {int(s) for s in query('--query-compute-apps=pid').splitlines()}
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    if pid is not None:
        return not (users - {pid})
    return not users and 0 <= used <= 256 and 0 <= busy < 5


def release(worker, grace):
    worker.terminate()
    try:
        return worker.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        worker.kill()
        return worker.wait()


def supervise(probe, start, cancelled, *, sleep=time.sleep, interval=60, samples=3,
              check=5, grace=20, cooldown=300, max_kills=3):
    streak = kills = 0
    while not cancelled():
        streak = streak + 1 if probe(None) else 0
        if streak < samples:
            sleep(interval)
            continue
        print('GPU available. Starting worker.', flush=True)
        worker = start()
        yielding = False
        try:
            while (code := worker.poll()) is None:
                if cancelled() or not probe(worker.pid):
                    yielding = True
                    code = release(worker, grace)
                    break
                sleep(check)
        finally:
            if worker.poll() is None:
                release(worker, grace)
        if cancelled():
            return 130
        if code == 0:
            return 0
        if code == KILLED and not yielding:
            kills += 1
            if kills >= max_kills:
                print('Repeated unexplained SIGKILL. Check OOM and allocation.', flush=True)
                return 137
        elif code not in (75, -signal.SIGTERM, KILLED):
            return code if code > 0 else 128 - code
        print(f'Worker interrupted ({code}). Waiting for idle GPU.', flush=True)
        streak = 0
        sleep(cooldown)
    return 130


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpu', required=True, help='physical GPU index or UUID within your allocation')
    parser.add_argument('--hold', type=Path, required=True, help='pause while this file exists')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    cmd = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not cmd:
        parser.error('expected a direct single-process worker command')
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    def sleep(seconds):
        deadline = time.monotonic() + seconds
        while not stopped and (left := deadline - time.monotonic()) > 0:
            time.sleep(min(1, left))

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop)
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=args.gpu, CUDA_DEVICE_ORDER='PCI_BUS_ID')
    return supervise(lambda pid: available(args.gpu, args.hold, pid),
                     lambda: subprocess.Popen(cmd, env=env, start_new_session=True),
                     lambda: stopped, sleep=sleep)


if __name__ == '__main__':
    raise SystemExit(main())
