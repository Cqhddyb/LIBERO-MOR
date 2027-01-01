"""Read-only OFT dependency preflight. No network, installations, model imports or inference."""
import argparse
import ast
import email
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
from urllib.parse import unquote, urlsplit
import zipfile

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import cpython_tags, compatible_tags
from packaging.utils import canonicalize_name as norm, parse_wheel_filename
from packaging.version import Version

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from code449 import need, pin, sha, plain, pinned, OFT, TRANSFORMERS

LOCK = 'e2716ceb15166a5ed3e0eadfd1e68902860c85855b541716a943f4f7b7933c2f'
ROOTS = {'torch','torchvision','timm','tokenizers','huggingface-hub','safetensors','accelerate','diffusers',
         'numpy','pillow','draccus','json-numpy','jsonlines','rich','absl-py','packaging','pyyaml','tqdm',
         'filelock','regex','requests','sentencepiece','protobuf'}


def locked():
    doc = json.loads((HERE/'runtime.json').read_bytes())
    need(pin(doc)==LOCK and pin(json.loads((HERE/'exports.json').read_bytes()))==doc['exports'],
         'runtime or export receipt changed')
    pinned()
    return doc


def tags_for_target():
    # Target, not the Python host running the checker. No musl or unqualified linux wheels.
    platforms = ['manylinux_2_%d_x86_64'%n for n in range(5,29)]
    platforms += ['manylinux%s_x86_64'%s for s in ('1','2010','2014')]
    return set(cpython_tags((3,10),abis=['cp310'],platforms=platforms)) | set(
        compatible_tags((3,10),'cp310',platforms))


def validate(doc):
    packages,env = doc['dependencies'],doc['target']
    need(env['sys_platform']=='linux' and env['platform_machine']=='x86_64' and
         env['python_full_version']=='3.10.22' and env['extra']=='' and
         doc['platform']=='manylinux_2_28_x86_64','wrong environment')
    need(doc['fork']=='4.40.1' and 'transformers' not in packages and ROOTS<=set(packages),
         'missing direct requirement or competing transformers')
    for name,version in {'torch':'2.7.1+cu128','torchvision':'0.22.1+cu128','timm':'0.9.10',
                         'tokenizers':'0.19.1','sentencepiece':'0.1.99','draccus':'0.8.0'}.items():
        need(packages[name]['version']==version,'wrong inference profile: '+name)
    tags = tags_for_target()
    def check(text):
        dep = Requirement(text)
        name = norm(dep.name)
        need(not dep.url and not dep.extras and (not dep.marker or dep.marker.evaluate(env)),
             'unexpected non-default or inactive requirement')
        need(name=='python' or name in packages,'missing requirement: '+name)
        version = env['python_full_version'] if name=='python' else packages[name]['version']
        need(dep.specifier.contains(version),'unsatisfied requirement: '+text)
        return name
    for requirement in doc['required_by_fork']:
        check(requirement)
    reach = set()
    todo = list(ROOTS)
    edges = 0
    while todo:
        name = todo.pop()
        if name in reach:
            continue
        reach.add(name)
        item = packages[name]
        fn = item['filename']
        pkg,version,_,wheel_tags = parse_wheel_filename(fn)
        need(pkg==name and str(version)==item['version'] and bool(tags & wheel_tags) and
             SpecifierSet(item['python']).contains(env['python_full_version']), 'target mismatch: '+fn)
        remote = urlsplit(item['url'])
        pytorch = name in {'torch','torchvision'}
        domain = 'download-r2.pytorch.org' if pytorch else 'files.pythonhosted.org'
        need(remote.scheme=='https' and remote.netloc==domain and not remote.query and not remote.fragment and
             unquote(remote.path.split('/')[-1])==fn and '/' not in fn and '\\' not in fn and
             all(re.fullmatch('[0-9a-f]{64}',item[k]) for k in ('metadata','sha256')), 'unexpected origin')
        for text in item['requires']:
            todo.append(check(text))
            edges += 1
    need(set(packages)==reach,'unreachable distribution')
    return dict(distributions=len(reach),active_edges=edges,fork_requirements=len(doc['required_by_fork']))


def metadata(name,item,raw,env):
    need(sha(raw)==item['metadata'],'metadata digest: '+name)
    message = email.message_from_bytes(raw)
    need(norm(message['Name'])==name and Version(message['Version'])==Version(item['version']) and
         message.get('Requires-Python','')==item['python'],'wrong metadata identity')
    requirements = [Requirement(t) for t in message.get_all('Requires-Dist',[])]
    active = sorted(str(r) for r in requirements if not r.marker or r.marker.evaluate(env))
    need(active==item['requires'],'missing or extra dependency: '+name)


def file_check(path):
    st = plain(path)
    need(path.is_absolute() and path.resolve(strict=True)==path and stat.S_ISREG(st.st_mode) and st.st_nlink==1,
         'linked or nonregular input')
    return st.st_size


def wheel_metadata(path,item):
    size = file_check(path)
    need(item['bytes'] is None or size==item['bytes'],'wrong wheel size')
    with path.open('rb') as stream:
        h = hashlib.sha256()
        while block := stream.read(8<<20):
            h.update(block)
        need(h.hexdigest()==item['sha256'],'wheel hash: '+item['filename'])
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            members = [i for i in z.infolist() if i.filename.endswith('.dist-info/METADATA')]
            need(len(members)==1 and members[0].file_size<=8_000_000,'ambiguous metadata')
            return z.read(members[0])


def inspect(doc,folder,wheels=False):
    folder = folder.absolute()
    need(folder.resolve(strict=True)==folder and stat.S_ISDIR(plain(folder).st_mode),'wrong input folder')
    packages = doc['dependencies']
    if wheels:
        need({p.name for p in folder.iterdir()}=={v['filename'] for v in packages.values()},'wheel set mismatch')
    for name,item in packages.items():
        if wheels:
            raw = wheel_metadata(folder/item['filename'],item)
        else:
            path = folder/(item['filename']+'.metadata')
            need(file_check(path)<=8_000_000,'oversize metadata')
            raw = path.read_bytes()
        metadata(name,item,raw,doc['target'])
    return len(packages)


# Neither the project source root nor a training environment belongs on the dependency path.
RESERVED = frozenset(('experiments','prismatic','transformers','transformers_modules','libero','mujoco',
                      'robosuite','tensorflow','tensorflow_datasets','tensorflow_graphics','dlimp','wandb',
                      'sitecustomize','usercustomize'))


def check_layer(doc,folder):
    """Metadata/namespace screen for a dedicated --target directory. Does not prove file integrity."""
    folder = folder.absolute()
    need(folder.resolve(strict=True)==folder and stat.S_ISDIR(plain(folder).st_mode),'wrong target folder')
    items = doc['dependencies']
    seen = set()
    for entry in folder.iterdir():
        st = plain(entry)
        need(entry.name.partition('.')[0].lower() not in RESERVED and
             not entry.name.lower().endswith(('.egg-link','.egg-info','.egg','.zip')),'competing import or overlay')
        if not entry.name.lower().endswith('.dist-info'):
            continue
        need(stat.S_ISDIR(st.st_mode),'not a distribution directory')
        path = entry/'METADATA'
        need(file_check(path)<=8_000_000,'oversize metadata')
        raw = path.read_bytes()
        name = norm(email.message_from_bytes(raw)['Name'] or '')
        need(name in items and name not in seen,'unknown or duplicate distribution')
        item = items[name]
        need(entry.name=='-'.join(item['filename'].split('-')[:2])+'.dist-info','mislabeled distribution')
        metadata(name,item,raw,doc['target'])
        seen.add(name)
    need(seen==set(items),'incomplete target layer')
    return len(seen)


def source_routes(repo,fork):
    # The pinned OFT import under `experiments` is a namespace. An extra regular package would take precedence.
    need(fork.name=='transformers' and {p.name for p in fork.parent.iterdir()}=={'transformers'},
         'do not put a general source root on sys.path')
    need((fork/'__init__.py').is_file() and (repo/'prismatic/__init__.py').is_file() and
         not (repo/'experiments/__init__.py').exists() and not (repo/'experiments/robot/__init__.py').exists() and
         all((repo/'experiments/robot'/p).is_file() for p in ('openvla_utils.py','robot_utils.py')),
         'unexpected package routing')


def syntax(path,name):
    tree = ast.parse(path.read_bytes())
    entry, = [x for x in tree.body if isinstance(x,ast.Assign) and getattr(x.targets[0],'id',None)==name]
    return ast.literal_eval(entry.value)


def source_check(doc,repo,fork):
    from exports449 import check
    source_routes(repo,fork)
    need(pin(check({OFT:repo,TRANSFORMERS:fork}))==doc['exports'],'wrong code roots')
    required = syntax(fork/'dependency_versions_check.py','pkgs_to_check_at_runtime')
    table = syntax(fork/'dependency_versions_table.py','deps')
    need(syntax(fork/'__init__.py','__version__')==doc['fork'] and
         [table[k] for k in required]==doc['required_by_fork'],'unexpected fork runtime guards')
    return True


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--metadata',type=Path,help='Directory containing selected .whl.metadata files')
    cli.add_argument('--wheels',type=Path,help='Directory containing exactly the pinned wheel set')
    cli.add_argument('--layer',type=Path,help='Metadata and shadow checks only, no .pth files executed')
    cli.add_argument('--sources',type=Path,nargs=2,metavar=('OFT','FORK'))
    args = cli.parse_args()
    doc = locked()
    output = validate(doc)
    output.update(lock=LOCK,metadata_checked=0,wheels_checked=0,sources_checked=False,layer_metadata_checked=0,
                  imports_verified=False,model_loaded=False,issued=0)
    if args.metadata:
        output['metadata_checked'] = inspect(doc,args.metadata)
    if args.wheels:
        output['wheels_checked'] = inspect(doc,args.wheels,True)
    if args.layer:
        output['layer_metadata_checked'] = check_layer(doc,args.layer)
    if args.sources:
        output['sources_checked'] = source_check(doc,*args.sources)
    print(json.dumps(output,sort_keys=True))


if __name__=='__main__':
    main()
