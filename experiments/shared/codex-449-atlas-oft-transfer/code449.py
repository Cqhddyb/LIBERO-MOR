"""Offline source and dispatch checks. Never import upstream model or tokenizer code."""
import argparse
import ast
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from snapshot449 import need, manifest, STATS, LOCK

CODE = 'a2624dc2bb75752121bb844ec03952f36980dbaf4df5cee72cc9915eaf64da96'
OFT = 'openvla-oft'
TRANSFORMERS = 'transformers-openvla-oft'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pin(data):
    return sha(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii'))


def pinned():
    data = json.loads((HERE/'code.json').read_bytes())
    need(pin(data)==CODE, 'source identity changed')
    notes = json.loads((HERE.parents[2]/'docs/assets_sources.json').read_bytes())['source_code_snapshots']
    for name,expected in data.items():
        row, = [r for r in notes if r['checkout']==name]
        need(row['head']==expected['revision'], 'unexpected checkout')
    return data


def plain(p):
    st = p.lstat()
    need(not (getattr(st,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
              stat.S_ISLNK(st.st_mode) or os.path.ismount(p)), 'link or mount')
    return st


def checkout(path, info):
    """Isolated exports only. No extra importable files, bytecode or hidden overlays."""
    need(path.resolve(strict=True)==path and path.is_dir() and not path.is_symlink(), 'noncanonical source')
    files = {}
    def scan(root):
        for p in root.iterdir():
            st = plain(p)
            if stat.S_ISDIR(st.st_mode):
                scan(p)
                continue
            k = p.relative_to(path).as_posix()
            need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and len(files)<info['count'], 'unexpected file')
            data = p.read_bytes()
            files[k] = [len(data),hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()]
            if k in info['observed']:
                need(sha(data)==info['observed'][k], 'source mismatch: '+k)
    scan(path)
    need(len(files)==info['count'] and pin(files)==info['manifest'] and
         set(info['observed']).issubset(files), 'incomplete, extra or changed source tree')


def checked_file(path, item):
    data = path.read_bytes()
    need([len(data),sha(data)]==item, 'unexpected metadata')
    return data


def configuration(ckpt):
    files = manifest()['files']
    def load(name):
        return json.loads(checked_file(ckpt/name,files[name]))
    cfg = load('config.json')
    need(cfg['model_type']=='openvla' and cfg['auto_map']==dict(AutoConfig='configuration_prismatic.OpenVLAConfig',
         AutoModelForVision2Seq='modeling_prismatic.OpenVLAForActionPrediction'), 'unexpected auto classes')
    need(load('processor_config.json')['auto_map']=={'AutoProcessor':'processing_prismatic.PrismaticProcessor'},
         'processor path')
    index = load('model.safetensors.index.json')['weight_map']
    counts = Counter(index.values())
    expected = {f'model-{i:05d}-of-00004.safetensors':n for i,n in enumerate((760,109,112,1),1)}
    need(counts==expected, 'shard index')
    norm = load('dataset_statistics.json')[STATS]
    for name,n in [('action',7),('proprio',8)]:
        lo,hi = (norm[name][k] for k in ('q01','q99'))
        need(len(lo)==len(hi)==n and all(math.isfinite(x) and math.isfinite(y) and x<y
             for x,y in zip(lo,hi,strict=True)), 'normalization range')
    need(norm['action']['mask']==[True]*6+[False], 'gripper mask')
    return dict(statistics=STATS,action_dimensions=7,proprio_dimensions=8,index_entries=len(index),shards=counts)


def compare(ckpt, repo):
    """Explain the differences; keep the two sets of bytes separately pinned regardless."""
    files = manifest()['files']
    sources = pinned()[OFT]['observed']
    result = {}
    for name in ('configuration_prismatic.py','processing_prismatic.py','modeling_prismatic.py'):
        key = 'prismatic/extern/hf/'+name
        source = (repo/key).read_bytes()
        need(sha(source)==sources[key], 'not a reviewed source file')
        actual = checked_file(ckpt/name,files[name])
        if name.startswith('configuration'):
            need(source==actual, 'configuration drift')
            result[name]='byte_identical'
        elif name.startswith('processing'):
            without_blank = lambda b:[x for x in b.splitlines() if x.strip()]
            need(without_blank(source)==without_blank(actual) and len(actual.splitlines())==len(source.splitlines())+5,
                 'unexpected processor difference')
            result[name]='five_additional_blank_lines'
        else:
            def split(b):
                tree = ast.parse(b)
                fn, = [n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_run_diffusion_prediction']
                lines = b.splitlines(keepends=True)
                return lines[:fn.lineno-1]+lines[fn.end_lineno:],fn.body
            left,lbody = split(source)
            right,rbody = split(actual)
            code = lambda body:ast.dump(ast.Module(body=body,type_ignores=[]))
            need(left==right and len(rbody)==len(lbody)+1 and
                 code(rbody[:1]+rbody[2:])==code(lbody) and isinstance(rbody[1],ast.Expr) and
                 ast.unparse(rbody[1])=='action_head.noise_scheduler.set_timesteps(action_head.num_diffusion_steps)',
                 'unexpected model logic difference')
            result[name]='diffusion_only_scheduler_setup'
    return result


def audit(ckpt,repo):
    return dict(snapshot=LOCK,source=CODE,config=configuration(ckpt),differences=compare(ckpt,repo),
                complete_checkout_verified=False,weight_tensors_loaded=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot',type=Path,required=True)
    parser.add_argument('--repo',type=Path,required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.snapshot,args.repo),sort_keys=True))
