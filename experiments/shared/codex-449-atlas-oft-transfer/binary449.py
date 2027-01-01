"""Validate the exact Linux runtime bytes. No imports from inputs, installer, network or policy calls."""
import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import posixpath
import stat
import tarfile
import zipfile

HERE = Path(__file__).resolve().parent
RUNTIME = 'e2716ceb15166a5ed3e0eadfd1e68902860c85855b541716a943f4f7b7933c2f'
PYTHON = dict(artifact='cpython-3.10.22+20261009-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz',
              bytes=29319438,sha256='caa66b308e10f35b8114054df7d927903f971f631cfa3237b84c40d5d5f35549',
              uv='26bb5c78b06c26b55bf29f766eeb5ab703ad0f1d',
              inventory='1938af2abff3209664973c568757ac5c8be0d20edac54acbd8438cb19a52fd85')


def need(ok,reason):
    if not ok:
        raise ValueError(reason)


def pin(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode('ascii')).hexdigest()


def inputs():
    doc = json.loads((HERE/'runtime.json').read_bytes())
    need(pin(doc)==RUNTIME,'unverified binary specification')
    table = {r['filename']:r for r in doc['dependencies'].values()}
    need(len(table)==62,'nonunique wheel')
    return table


def regular(path):
    st = path.lstat()
    need(path.absolute()==path.resolve(strict=True) and stat.S_ISREG(st.st_mode) and st.st_nlink==1,
         'untrusted file: '+path.name)
    return st


def digest(stream):
    h = hashlib.sha256()
    for b in iter(lambda:stream.read(4<<20),b''):
        h.update(b)
    return h.hexdigest()


def verified(path,expected):
    st = regular(path)
    need(expected['bytes'] in (None,st.st_size),'size mismatch: '+path.name)
    with path.open('rb') as stream:
        need(digest(stream)==expected['sha256'],'unexpected bytes: '+path.name)
    return st.st_size


def archive_paths(z,filename):
    # Nested packages may carry private dist-info. Only the distribution at the root is install metadata.
    root = '-'.join(filename.split('-')[:2])+'.dist-info'
    seen,roots = set(),set()
    for member in z.infolist():
        key = member.filename.rstrip('/') if member.is_dir() else member.filename
        parts = key.split('/')
        mode = stat.S_IFMT(member.external_attr>>16)
        need(member.orig_filename==member.filename and member.filename==key+('/' if member.is_dir() else '') and
             all(x not in ('','.','..') for x in parts) and '\\' not in key and ':' not in key and
             mode in (0,stat.S_IFDIR if member.is_dir() else stat.S_IFREG) and key not in seen,
             'unsafe or duplicate wheel member')
        if parts[0].endswith('.dist-info'):
            roots.add(parts[0])
        seen.add(key)
    need(roots=={root} and root+'/METADATA' in seen,'wrong or ambiguous top-level metadata')
    return z.getinfo(root+'/METADATA')


class Files:
    """All archive streams are fully read even when identical members coalesce."""
    def __init__(self, sink=None):
        self.index = {}
        self.shared = 0
        self.sink = sink

    def add(self,name,stream,size,mode,record=None):
        need(all(part not in ('','.','..') for part in name.split('/')) and '\\' not in name and ':' not in name,
             'unsafe extraction path')
        executable = bool(mode&0o111)
        prior = self.index.get(name)
        if prior is not None:
            need(name=='layer/nvidia/__init__.py' and not executable and size==0,'unexpected overlay')
        out = self.sink(name,executable) if self.sink and prior is None else None
        h = hashlib.sha256()
        total = 0
        try:
            while block := stream.read(4<<20):
                total += len(block)
                need(total<=size,'long member')
                h.update(block)
                if out is not None:
                    need(out.write(block)==len(block),'short write')
        finally:
            if out is not None:
                out.close()
        need(total==size,'short member')
        if record is not None:
            proof = base64.urlsafe_b64encode(h.digest()).decode('ascii').rstrip('=')
            need(record==['sha256='+proof,str(size)],'wheel RECORD mismatch: '+name)
        entry = [size,h.hexdigest(),executable]
        need(self.index.setdefault(name,entry)==entry,'conflicting bytes')
        self.shared += prior is not None

    def describe(self):
        return dict(files=len(self.index),bytes=sum(v[0] for v in self.index.values()),sha256=pin(self.index),
                    executable=sum(v[2] for v in self.index.values()),coalesced=self.shared)


def interpreter(path,files):
    need(path.name==PYTHON['artifact'],'wrong interpreter')
    verified(path,PYTHON)
    links = {}
    with tarfile.open(path,'r:gz') as source:
        for m in source:
            need(m.name.startswith('python/') and all(x not in ('','.','..') for x in m.name.split('/'))
                 and '\\' not in m.name and ':' not in m.name and m.name not in links and m.name not in files.index,
                 'bad interpreter path')
            if m.issym():
                # Validate the original alias table, but install NO links. Use bin/python3.10 itself.
                dest = posixpath.normpath(posixpath.join(posixpath.dirname(m.name),m.linkname))
                need(dest.startswith('python/') and not posixpath.isabs(m.linkname),'external alias')
                links[m.name] = dest
            else:
                need(m.isfile(),'unexpected tar member')
                with source.extractfile(m) as stream:
                    files.add(m.name,stream,m.size,m.mode)
    need(len(links)==1049 and set(links.values())<=set(files.index) and files.index['python/bin/python3.10'][2],
         'unresolved interpreter aliases')
    return dict(omitted_links=len(links),aliases=pin(links))


def wheel(path,item,files):
    size = verified(path,item)
    with zipfile.ZipFile(path) as z:
        meta = archive_paths(z,path.name)
        need(hashlib.sha256(z.read(meta)).hexdigest()==item['metadata'],'metadata drift')
        record = meta.filename.rsplit('/',1)[0]+'/RECORD'
        table = {}
        for row in csv.reader(io.StringIO(z.read(record).decode('utf8'))):
            need(len(row)==3 and row[0] not in table,'bad RECORD row')
            table[row[0]] = row[1:]
        need(set(table)=={m.filename for m in z.infolist() if not m.is_dir()} and table[record]==['',''],
             'RECORD coverage')
        for m in z.infolist():
            if not m.is_dir():
                # Keep all archive paths, including non-import data. Never process .pth or scripts.
                with z.open(m) as stream:
                    files.add('layer/'+m.filename,stream,m.file_size,m.external_attr>>16,
                              None if m.filename==record else table[m.filename])
    return size


def scan(folder,python,sink=None):
    wheels = inputs()
    need(folder.absolute()==folder.resolve(strict=True) and set(wheels)=={f.name for f in folder.iterdir()},
         'wheelhouse has missing or extra files')
    py,packages = Files(sink),Files(sink)
    aliases = interpreter(python,py)
    total = sum(wheel(folder/k,v,packages) for k,v in sorted(wheels.items()))
    receipt = dict(runtime=RUNTIME,interpreter=dict(archive=PYTHON,**aliases,tree=py.describe()),layer=packages.describe(),
                   wheel_count=len(wheels),wheel_bytes=total)
    return receipt, {**py.index,**packages.index}


def installed(root,expected):
    need(root.absolute()==root.resolve(strict=True) and root.is_dir(),'invalid layer root')
    found = {}
    for path in root.rglob('*'):
        need(not path.is_symlink() and not path.is_mount(),'linked entry')
        if path.is_dir():
            continue
        name = path.relative_to(root).as_posix()
        st = regular(path)
        need(name in expected and stat.S_IMODE(st.st_mode) in (0o400,0o500),'unexpected path or permissions')
        with path.open('rb') as f:
            found[name] = [st.st_size,digest(f),bool(st.st_mode&0o111)]
        need(found[name]==expected[name],'installed file mismatch: '+name)
    need(found==expected,'incomplete runtime')
    return pin(found)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('wheels',type=Path)
    cli.add_argument('python',type=Path)
    cli.add_argument('--installed',type=Path,help='Optional read-only linux tree, not a normal environment')
    args = cli.parse_args()
    receipt,index = scan(args.wheels,args.python)
    need(receipt==json.loads((HERE/'binary.json').read_bytes()),'unexpected binary receipt')
    if args.installed:
        print('installed',installed(args.installed,index))
    print('binary',pin(receipt),'files',len(index),'identity',pin(index))
