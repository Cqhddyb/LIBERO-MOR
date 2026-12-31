"""Build the no-simulator alignment export only from the verified complete panel."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tail367 as tail
from plan367 import HERE, ROOT, encode, group, need, read, task


def files():
    summary = tail.verify()
    docs = tail.originals()+read(HERE/'tail-11-95.json.gz')
    starts = []
    for i in summary['paired_ids']:
        pair = docs[i]['screens']
        need(pair[0] == pair[1] and not tail.audit.screen(pair), 'unequal or incomplete start')
        ref = pair[0]['start']
        starts.append(dict(index=i, seed=group(i)['seed'], requests=group(i)['requests'],
                           reference=dict(reset=ref['reset'], end=ref['end'], gap_um=ref['gap_um'], rgb=pair[0]['rgb'])))
    catalog = dict(version=task.VERSION, ledger=summary['ledger'], requests=summary['requests'], starts=starts)
    job = task.generate(0,0)[0]
    binding = dict(request=job['request'], index=0, role=0, seed=job['seed'], start=starts[0]['reference'],
                   bddl=job['bddl'], hz=20)
    measured = docs[0]['arms'][0]
    example = dict(binding=binding, wall_ns=measured['wall_ns'], signals=measured['motion']['signals'])
    members = {'catalog.json':encode(catalog)+b'\n', 'example.json':encode(example)+b'\n'}
    for name in ('align.py','portable.md','vla_diag_atlas.py','vla_diag_atlas_slide.py','vla_diag_atlas_depth_alignment.py'):
        source = (ROOT/'scripts' if name.startswith('vla_diag_') else HERE)/name
        need(source.resolve(strict=True) == source, 'indirect source')
        members['README.md' if name == 'portable.md' else name] = source.read_bytes().replace(b'\r\n', b'\n')
    contents = BytesIO()
    with ZipFile(contents, 'w') as output:
        for name, data in sorted(members.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            output.writestr(info,data)
    return contents.getvalue(), sha256(members['catalog.json']).hexdigest(), summary


def verify(data, pin, summary):
    with TemporaryDirectory() as temp, ZipFile(BytesIO(data)) as bundle:
        need(len(bundle.namelist()) == 7 and all(Path(p).name == p for p in bundle.namelist()) and
             bundle.testzip() is None, 'archive contents')
        bundle.extractall(temp)
        def invoke(*args, ok=True, anchor=pin):
            result = subprocess.run([sys.executable, '-B', '-I', '-S', 'align.py', '--pin', anchor, *args],
                                    cwd=temp, capture_output=True, timeout=30)
            need(result.returncode == (0 if ok else 1), result.stderr[-256:])
            if ok:
                return json.loads(result.stdout)
        result = invoke('--list')
        need(result['qualified_indices'] == summary['paired_ids'] and result['requests'] == summary['qualified_requests'],
             'not the complete roster')
        x = invoke('--judge', 'example.json')
        need(x['assigned']['strict'] and x['swapped_diagnostic_only']['relation20'] and
             not x['swapped_diagnostic_only']['strict'] and not x['certified_model_score'], 'wrong example score')
        for j in (0,1):
            out = f'role-{j}'
            invoke('--export','0',str(j),out)
            job, bddl = task.generate(0,j)
            need((Path(temp)/out/'generated.bddl').read_bytes() == bddl.encode() and
                 (Path(temp)/out/'instruction.txt').read_bytes() == job['instruction'].encode(), 'wrong task')
        invoke('--export','0','1','role-1',ok=False)
        invoke('--export','10','0','excluded',ok=False)
        invoke('--list',ok=False,anchor='0'*64)
        example = read(Path(temp)/'example.json')
        for change in (lambda e:e['signals'].pop(), lambda e:e['binding']['start'].update(gap_um=101001),
                       lambda e:e['binding'].update(request='other'),lambda e:e.update(wall_ns=task.WALL_NS)):
            bad = deepcopy(example)
            change(bad)
            (Path(temp)/'test.json').write_bytes(encode(bad))
            invoke('--judge','test.json',ok=False)


if __name__ == '__main__':
    need(len(sys.argv) == 2, 'pass a new output ZIP path')
    raw, anchor, panel = files()
    verify(raw, anchor, panel)
    with Path(sys.argv[1]).open('xb') as out:
        out.write(raw)
    print('bytes',len(raw),'sha256',sha256(raw).hexdigest(),'catalog',anchor)
