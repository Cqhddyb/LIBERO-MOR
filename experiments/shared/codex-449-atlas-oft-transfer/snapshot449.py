"""Read-only offline OFT snapshot verification. No Hugging Face, PyTorch, pickle or model imports."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import stat

HERE = Path(__file__).resolve().parent
LOCK = '1ffc021a607353511d14bd99cdc1312b16154c80ad3ecab1b0d1d963131a7157'
REVISION = '638918f3d1c2e43a39a8a20772bdb8b91835e4b7'
STATS = 'libero_object_no_noops'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def manifest():
    raw = (HERE/'snapshot.json').read_bytes().replace(b'\r\n',b'\n')
    need(raw.endswith(b'\n') and hashlib.sha256(raw[:-1]).hexdigest()==LOCK, 'changed manifest')
    data = json.loads(raw)
    files = data['files']
    src = json.loads((HERE.parents[2]/'docs/assets_sources.json').read_bytes())
    old, = [m for m in src['models'] if m['model']=='OpenVLA-OFT']
    need(data['repo']==old['repository'] and data['revision']==REVISION and
         old['cached_revision_candidates'][REVISION]==len(files)==25 and
         sum(n for n,_ in files.values())==15939168050, 'not the pinned joint distribution')
    text = (HERE.parent/'codex-007/oft.py').read_text('utf8')
    literal, = [x.value for x in ast.parse(text).body if isinstance(x,ast.Assign) and
                isinstance(x.targets[0],ast.Name) and x.targets[0].id=='FILES']
    prior = ast.literal_eval(literal)
    need(len(prior)==8 and all(files[k][1]==d for k,d in prior.items()), 'historical commitments disagree')
    return data


def inspect_tree(base, files):
    """Require an isolated, quiescent folder. Never open links or descend into unlisted folders."""
    need(base.absolute()==base.resolve(strict=True), 'noncanonical root')
    remaining = set(files)
    dirs = {Path(k).parent.as_posix() for k in files}
    def visit(folder):
        for p in folder.iterdir():
            k = p.relative_to(base).as_posix()
            st = p.lstat()
            need(not getattr(st,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT and
                 not stat.S_ISLNK(st.st_mode), 'linked entry')
            if stat.S_ISDIR(st.st_mode):
                need(k in dirs and not os.path.ismount(p), 'unexpected or mounted folder')
                visit(p)
                continue
            need(k in remaining and stat.S_ISREG(st.st_mode) and st.st_nlink==1, 'unexpected or shared file')
            size, expected = files[k]
            need(st.st_size==size, 'wrong size: '+k)
            check = hashlib.sha256()
            with p.open('rb') as f:
                for block in iter(lambda:f.read(8<<20),b''):
                    check.update(block)
            need(check.hexdigest()==expected, 'digest mismatch: '+k)
            if k=='dataset_statistics.json':
                need(STATS in json.loads(p.read_bytes()), 'no transfer statistic')
            remaining.remove(k)
    visit(base)
    need(not remaining, 'missing files')


def verify(base):
    data = manifest()
    if base is not None:
        inspect_tree(base,data['files'])
    return dict(revision=data['revision'],manifest=LOCK,files=len(data['files']),
                checked_payloads=0 if base is None else len(data['files']),
                declared_bytes=sum(n for n,_ in data['files'].values()),
                matches_007=8,executed_model=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot',type=Path,help='Optional isolated snapshot; default checks only the public metadata.')
    print(json.dumps(verify(parser.parse_args().snapshot),sort_keys=True))
