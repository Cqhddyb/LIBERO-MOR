"""Stage exact OFT binaries under a new, private Linux directory; never execute them."""
import argparse
import json
import os
from pathlib import Path
import stat
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import binary449 as binary
from binary449 import need, pin
import code449 as code

RECEIPT = '2424ebb55159d4e0a894b679ae5faad1b1315646e7f55d569ae3b7d14167dc7e'
INDEX = '865b36a4786ed5181622d4847b50b1121b67cbc69564ede940a35ab94aa1411a'


def private(folder):
    need(folder.is_absolute() and folder.resolve(strict=True)==folder and not folder.is_mount(),
         'noncanonical or mounted path')
    st = folder.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,
         'private directory required')


class Destination:
    """Use an already trusted private parent and a fresh child; never follow links or reuse targets."""
    def __init__(self, root):
        private(root.parent)
        root.mkdir(mode=0o700)
        private(root)
        self.root = root

    def __call__(self, name, executable):
        parts = name.split('/')
        need(len(parts)>=2 and parts[0] in ('python','layer') and all(x not in ('','.','..') for x in parts)
             and '\\' not in name and ':' not in name, 'invalid path')
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(self.root,flags)
        try:
            device = os.fstat(fd).st_dev
            for part in parts[:-1]:
                try:
                    os.mkdir(part,mode=0o700,dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part,flags,dir_fd=fd)
                os.close(fd)
                fd = child
                st = os.fstat(fd)
                need(st.st_dev==device and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,
                     'foreign directory')
            mode = 0o500 if executable else 0o400
            handle = os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode,dir_fd=fd)
            return os.fdopen(handle,'wb')
        finally:
            os.close(fd)


def sources(root):
    private(root)
    repo = root/'oft'
    fork = root/'fork'/'transformers'
    need({f.name for f in root.iterdir()}=={'oft','fork'} and
         {f.name for f in fork.parent.iterdir()}=={'transformers'},'unexpected source roots')
    spec = code.pinned()
    for path,key in ((repo,code.OFT),(fork,code.TRANSFORMERS)):
        private(path)
        code.checkout(path,spec[key])
    return {k:v['count'] for k,v in spec.items()}


def readback(root, index):
    need(pin(index)==INDEX, 'unexpected member index')
    private(root)
    dirs = {parent for name in index for parent in (root/name).parents if root in parent.parents}
    for path in root.rglob('*'):
        need(path.lstat().st_uid==os.getuid(), 'foreign entry')
        if path.is_dir():
            need(path in dirs,'unlisted directory')
            private(path)
    need(binary.installed(root,index)==INDEX,'read-back mismatch')
    return dict(identity=INDEX,files=len(index),bytes=sum(v[0] for v in index.values()))


def stage(assets, root):
    private(assets)
    need(not os.path.lexists(root/'runtime.index.json') and not os.path.lexists(root/'runtime'),
         'destination exists')
    expected = json.loads((HERE/'binary.json').read_bytes())
    need(pin(expected)==RECEIPT,'binary receipt drift')
    source_counts = sources(assets/'source')
    sink = Destination(root/'runtime')
    receipt,index = binary.scan(assets/'wheels',assets/'python'/binary.PYTHON['artifact'],sink)
    need(receipt==expected and pin(index)==INDEX,'staged bytes not as registered')
    actual = readback(sink.root,index)
    with (root/'runtime.index.json').open('xb') as out:
        out.write(json.dumps(index,sort_keys=True,separators=(',',':')).encode())
        os.fchmod(out.fileno(),0o400)
    return dict(receipt=RECEIPT,installed=actual,sources=source_counts,upstream_executed=False,issued=0)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('assets',type=Path,help='Private folder: wheels/, python/ (archive), source/{oft,fork/transformers}')
    cli.add_argument('root',type=Path,help='Existing 0700 private parent; runtime/ and runtime.index.json must be new')
    args = cli.parse_args()
    need(sys.platform=='linux' and sys.flags.no_site and sys.flags.isolated and sys.flags.dont_write_bytecode
         and os.environ.get('CUDA_VISIBLE_DEVICES')=='','use Linux CPU-only -B -I -S')
    os.umask(0o077)
    print(json.dumps(stage(args.assets,args.root),sort_keys=True))
