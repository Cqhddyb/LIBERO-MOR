"""Standalone checks shared with the policy process. No simulator or data imports."""
from hashlib import sha256


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest_file(path):
    require(not path.is_symlink() and path.is_file(), 'Unexpected input file')
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()
