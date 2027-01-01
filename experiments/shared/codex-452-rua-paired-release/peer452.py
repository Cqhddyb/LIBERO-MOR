"""Build the frozen 393 worker for one CPU-only Windows stack. Never import the model here."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'codex-393-rua-order-selector'
sys.path.insert(0, str(SOURCE))
import peer393 as src
from peer393 import need, enc, pin, read, save, sha, valid

PARENT = 'c3c61561936bc956525491324e47c332d695918fd03307d765fdc637fbab3c14'
STACK = dict(src.medium.STACK, torch='2.7.1+cpu', torchvision='0.22.1+cpu', Pillow='12.3.0')


def package():
    need(src.lock() == PARENT, 'unexpected base worker')
    files = src.package()
    # Only the interpreter, hidden device and wheel profile change, not generation or the grammar.
    edits = {
        'brain393.py': [('3.12.16', '3.10.22'), ("os.getenv('CUDA_VISIBLE_DEVICES')==''",
                       "os.getenv('CUDA_VISIBLE_DEVICES')=='-1'"),
                       ("torch.__version__=='2.7.1+cu126'", "torch.__version__=='2.7.1+cpu' and torch.version.cuda is None")],
        'brain369.py': [("torch='2.7.1'", "torch='2.7.1+cpu'"), ("torchvision='0.22.1'", "torchvision='0.22.1+cpu'"),
                       ("Pillow='13.0.0'", "Pillow='12.3.0'")]}
    for name, pairs in edits.items():
        data = files[name].decode('utf8')
        for old, new in pairs:
            need(data.count(old) == 1, 'unexpected profile literal')
            data = data.replace(old, new)
        compile(data, name, 'exec')
        files[name] = data.encode('utf8')
    return files


def descriptor():
    return dict(src.protocol(), python='3.10.22', device='windows-x64-cpu-only', stack=STACK,
                worker={k:sha(v) for k,v in package().items()}, parent=PARENT,
                host=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
                wheels=pin(read(HERE/'wheels.json')))


def enrollment():
    d = descriptor()
    # Hold the expected responses, tokenization and repeatability fixed to the original grey gate.
    src.gate()
    return dict(read(SOURCE/'gate.json'), stack=STACK, code=[d['worker'][k] for k in src.NAMES])


def qualify(record):
    need(enc(record) == enc(enrollment()), 'media, stack, code, tokenizer, repeat or grey decision drift')
    return pin(record)


def verify_snapshot(root):
    from hashlib import sha1, sha256
    snap = json.loads(package()['snapshot.json'])
    need(root.resolve(strict=True)==root and set(snap['files'])=={p.name for p in root.iterdir()}, 'wrong root')
    for name, (size, expected) in snap['files'].items():
        p = root/name
        need(p.resolve()==p and p.is_file() and p.stat().st_size==size, 'noncanonical file')
        h = sha256() if len(expected)==64 else sha1(f'blob {size}\0'.encode())
        with p.open('rb') as f:
            while block := f.read(8 << 20):
                h.update(block)
        need(h.hexdigest()==expected, 'weight, tokenizer or processor drift')
    return src.SNAPSHOT
