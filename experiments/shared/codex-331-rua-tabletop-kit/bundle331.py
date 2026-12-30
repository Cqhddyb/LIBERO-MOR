"""Build or byte-check the four-table offline audit kit. No scans for archive content."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_STORED

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0,str(HERE))
import verify as v


def sources():
    data = {name:v.read(HERE,src,checkout=True) for name,src in
            [('README.md','portable.md'),('verify.py','verify.py'),('sources.json','sources.json')]}
    for name,digest in v.manifest(data['sources.json']).items():
        raw = v.read(REPO,name,checkout=True)
        v.require(v.sha(raw)==digest,'checkout differs from inventory: '+name)
        data[name] = raw
    return data


def pack(data):
    output = BytesIO()
    with ZipFile(output,'w',compression=ZIP_STORED) as z:
        for name,raw in sorted(data.items()):
            v.require(name in v.EXTRAS or v.allowed(name),'unlisted archive path')
            entry = ZipInfo(name,date_time=(1980,1,1,0,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100644<<16
            z.writestr(entry,raw)
    return output.getvalue()


def invoke(root,*args,ok=True):
    proc = subprocess.run([sys.executable,'-B','-I','-S',str(root/'verify.py'),*args],
                          capture_output=True,cwd=root.parent,timeout=180)
    v.require((proc.returncode==0)==ok,'unexpected kit exit: '+proc.stderr.decode(errors='replace')[-500:])
    return proc.stdout


def smoke(data,raw):
    with TemporaryDirectory() as tmp, ZipFile(BytesIO(raw)) as z:
        root = Path(tmp)/'audit kit'
        v.require(z.namelist()==sorted(data) and all(z.read(k)==b for k,b in data.items()),'member mismatch')
        z.extractall(root)  # Only our own bytes, never a supplied archive.
        out = invoke(root,'all')
        for label in (b'Synthetic exchange',b'Controls SHA-256:',b'paired.svg rebuilt and matched'):
            v.require(label in out,'missing standalone report')
        print(out.decode('ascii').replace('\r\n','\n'),end='')


def build(path,check):
    data = sources()
    raw = pack(data)
    desc = dict(files=len(data),bytes=len(raw),sha256=v.sha(raw),inventory_sha256=v.SOURCES)
    ref = HERE/'archive.json'
    if ref.exists():
        v.require(json.loads(ref.read_bytes(),object_pairs_hook=v.unique)==desc,'different release')
    if check:
        v.require(not path.is_symlink() and path.is_file() and path.stat().st_size==len(raw)
                  and raw==path.read_bytes(),'archive differs from local rebuild')
    smoke(data,raw)
    if not check:
        with path.open('xb') as f:
            f.write(raw)
    return desc


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--verify',action='store_true',help='compare to an existing ZIP instead of creating it')
    args = cli.parse_args()
    print(json.dumps(build(args.archive,args.verify),sort_keys=True))
