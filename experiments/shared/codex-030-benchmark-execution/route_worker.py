"""Pinned local upper policy, no access to scorer modules or task metadata via the protocol."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PIN_DIGEST = '22ccbf78a80807e5a4a3823000953215d3e5dc57c98f2d0fb11693b6c22bbcd4'


def pin():
    raw = (HERE/'router8_pin.json').read_bytes().replace(b'\r\n',b'\n')
    if hashlib.sha256(raw).hexdigest() != PIN_DIGEST:
        raise ValueError('Changed 8B pin')
    return json.loads(raw)


def verify_8b(checkpoint, key='qwen'):
    expected = pin()
    root = Path(checkpoint).resolve(strict=True)
    if key != 'qwen' or {p.name for p in root.iterdir()} != set(expected['files']):
        raise ValueError('Unexpected snapshot entries')
    for f, (size, oid) in expected['files'].items():
        p = root/f
        if p.is_symlink() or not p.is_file() or p.stat().st_size != size:
            raise ValueError('Incorrect file: '+f)
        h = hashlib.sha256() if len(oid) == 64 else hashlib.sha1(f'blob {size}\0'.encode())
        with p.open('rb') as stream:
            for b in iter(lambda:stream.read(8<<20),b''):
                h.update(b)
        if h.hexdigest() != oid:
            raise ValueError('Incorrect contents: '+f)
    return expected['revision']


if __name__ == '__main__':
    if sys.argv[1] == 'verify':
        print(verify_8b(sys.argv[2]))
        sys.exit(0)
    _, fd, size, checkpoint, prompt = sys.argv
    if size not in ('2b','8b') or hashlib.sha256(prompt.encode()).hexdigest() != (
            '28bc47540103b52b51fbeae2c06679a6c1770cccd2c8c26e9c4a76aeb5d3de77'):
        raise ValueError('Worker identity or prompt')
    sys.path.insert(0, str(HERE.parent/'codex-024-rua'))
    import qwen_tool
    # Exactly the 024 inference implementation. Only this dedicated interpreter sees the new verifier.
    if size == '8b':
        qwen_tool.verify_snapshot = verify_8b
    qwen_tool.PROMPT = prompt
    qwen_tool.main(int(fd), checkpoint)
