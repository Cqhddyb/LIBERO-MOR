"""AT08b: stream an allowlisted runtime to a fresh folder, validating files at both ends.

Standalone Linux utility; one role per invocation. No device use or networking here.
Transport the framed stream over a trusted, authenticated pipe. Not for untrusted inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import sys

WEIGHT='9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8'
ASSETS='lib/libero/assets/'
CACHE='token/models--HuggingFaceTB--SmolVLM2-500M-Video-Instruct'
ROOTS={
    'policy':('base',CACHE),
    'interpreter':('py/bin/python3.10','py/lib'),
    'simulator':('sim2/gl6','sim2/sim6'),
    'assets':tuple(ASSETS+p for p in ['scenes','textures','wall.xml','wall_frames.stl','serving_region.xml',
        *('stable_hope_objects/'+o for o in ('alphabet_soup','butter','chocolate_pudding','cream_cheese',
                                            'macaroni_and_cheese','milk','popcorn')),
        *('stable_scanned_objects/'+o for o in ('akita_black_bowl','plate','basket')),
        *('turbosquid_objects/'+o for o in ('red_coffee_mug','porcelain_mug','wooden_tray','white_yellow_mug'))])}
BASE={'config.json','model.safetensors','policy_postprocessor.json','policy_preprocessor.json',
      'policy_postprocessor_step_0_unnormalizer_processor.safetensors',
      'policy_preprocessor_step_5_normalizer_processor.safetensors'}
DENY={'.git','.ssh','.netrc','.env','.aws','__pycache__','bddl_files','init_files','demonstrations',
      'checkpoints','wandb','logs','outputs','datasets_cache','secrets','private','credentials'}
SUFFIX={'.pyc','.pyo','.bddl','.hdf5','.h5','.pem','.key','.log','.pth','.pt','.ckpt','.pkl','.mp4',
        '.safetensors','.npz','.prv','.env','.sqlite','.sqlite3','.binweights'}


def require(value,reason):
    if not value:
        raise ValueError(reason)


def permitted(group,name):
    path=PurePosixPath(name)
    if not name or path.is_absolute() or '..' in path.parts or str(path)!=name or '\\' in name:
        return False
    if set(path.parts)&DENY or path.name.startswith('.env') or path.name in {'id_rsa','id_ed25519'}:
        return False
    if not any(name==r or name.startswith(r+'/') for r in ROOTS[group]):
        return False
    if name.startswith('base/'):
        return str(path.parent)=='base' and path.name in BASE
    if name.startswith('token/'):
        return name==CACHE+'/refs/main' or (name.startswith(CACHE+'/snapshots/') and path.suffix in {'.json','.txt','.jinja','.model'})
    if group=='assets' and (path.suffix in {'.sh','.py','.ipynb','.zip','.tar','.gz'} or path.name.startswith('.')):
        return False
    # Do not copy package test certificates or training data bundled with dependencies.
    if path.suffix.lower() in SUFFIX:
        return name.endswith('/certifi/cacert.pem')
    return name!='py/lib/terminfo'


def files(root,group):
    root=root.resolve(strict=True)
    for prefix in ROOTS[group]:
        item=root/prefix
        require(item.resolve(strict=True)==item,'symlinked source root')
        if item.is_file():
            yield prefix
            continue
        for parent,dirs,names in os.walk(item,followlinks=False):
            dirs[:]=sorted(d for d in dirs if d not in DENY)
            for d in list(dirs):
                if (Path(parent)/d).is_symlink():
                    dirs.remove(d);names.append(d)
            for leaf in sorted(names):
                p=Path(parent)/leaf
                name=p.relative_to(root).as_posix()
                if not permitted(group,name):
                    continue
                if p.is_symlink():
                    link=os.readlink(p)
                    require(not os.path.isabs(link) and p.resolve(strict=True).is_relative_to(item), 'escaping link')
                else:
                    require(p.is_file(),'not a regular file')
                yield name


def line(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()+b'\n'


def header(p,name):
    st=p.lstat()
    if stat.S_ISLNK(st.st_mode):
        return [name,'link',os.readlink(p)]
    require(stat.S_ISREG(st.st_mode),'unexpected type')
    return [name,'exec' if st.st_mode & 0o111 else 'data',st.st_size]


def digest_stream(reader,n,writer=None):
    h=hashlib.sha256()
    while n:
        data=reader.read(min(n,1<<20))
        require(data,'stream truncated')
        if writer is not None:
            writer.write(data)
        h.update(data);n-=len(data)
    return h.hexdigest()


def package(root,group,writer):
    digest=hashlib.sha256();total=0
    manifest=sorted(files(root,group))
    require(manifest and len(manifest)==len(set(manifest)),'no files or duplicate path')
    if group=='policy':
        require({'base/'+n for n in BASE}.issubset(manifest) and CACHE+'/refs/main' in manifest,'missing base or tokenizer')
    for name in manifest:
        p=root/name
        entry=header(p,name)
        wire=line(entry)
        digest.update(wire)
        if writer is not None: writer.write(wire)
        if entry[1]!='link':
            with p.open('rb') as f:
                h=digest_stream(f,entry[2],writer)
            if name=='base/model.safetensors': require(h==WEIGHT,'weight drift')
            digest.update(h.encode());total+=entry[2]
    status=dict(group=group,files=len(manifest),bytes=total,sha256=digest.hexdigest())
    if writer is not None: writer.write(line(status))
    return status


def receive(dest,group,reader):
    dest.mkdir(mode=0o700,exist_ok=False)
    dest=dest.resolve()
    links=[];seen=set();total=0;digest=hashlib.sha256()
    while True:
        raw=reader.readline(16384)
        info=json.loads(raw)
        require(raw==line(info),'noncanonical header')
        if isinstance(info,dict): break
        name,kind,value=info
        require(permitted(group,name) and name not in seen and kind in ('link','data','exec'),'invalid path or type')
        seen.add(name);digest.update(raw)
        p=dest/name
        p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        if kind=='link':
            require(not os.path.isabs(value) and (p.parent/value).resolve().is_relative_to(dest),'unsafe link')
            links.append((p,value));continue
        require(type(value) is int and 0<=value<8*(1<<30),'invalid size')
        with p.open('xb') as f:
            h=digest_stream(reader,value,f)
        p.chmod(0o700 if kind=='exec' else 0o600)
        if name=='base/model.safetensors': require(h==WEIGHT,'unexpected model')
        digest.update(h.encode());total+=value
    require(not reader.read(1) and seen and info==dict(group=group,files=len(seen),bytes=total,
            sha256=digest.hexdigest()),'stream not verified')
    # All file writes are complete before links are created.
    for p,target in links: p.symlink_to(target)
    for p,_ in links: require(p.resolve(strict=True).is_relative_to(dest),'invalid destination link')
    require(package(dest,group,None)==info,'disk verification failed')
    with (dest/'verified.json').open('xb') as f: f.write(line(info))
    return info


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('pack','receive','verify','list'))
    p.add_argument('root',type=Path)
    p.add_argument('group',choices=ROOTS)
    args=p.parse_args();os.umask(0o077)
    if args.action=='pack':
        result=package(args.root.resolve(),args.group,sys.stdout.buffer)
        print(json.dumps(result),file=sys.stderr)
    elif args.action=='list':
        names=list(files(args.root.resolve(),args.group))
        print(args.group,len(names),sum((args.root/n).lstat().st_size for n in names))
    else:
        if args.action=='receive': result=receive(args.root,args.group,sys.stdin.buffer)
        else: result=package(args.root.resolve(),args.group,None)
        print(json.dumps(result))
