"""Build an allowlisted, deterministic, standard-library-only evaluation kit."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def inputs():
    yield HERE/'portable.md','README.md'
    yield HERE/'verify280.py','verify.py'
    for name in ('vla_diag_rua_followup','vla_diag_rua_precision','vla_diag_rua_timing_panel'):
        yield ROOT/'scripts'/(name+'.py'),'scripts/'+name+'.py'
    common = ['plan.json.gz','pilot.json.gz','rest.json.gz','card.json']
    names = {
        'codex-252-rua-learned-command-fidelity':['plan.json','tapes.json','card252.py','audit252.py','independent252.py',
             'control.json.gz','pilot.json.gz']+[f'shard{i}.json.gz' for i in range(6)],
        'codex-268-rua-motion-channel-factorial':['plan.json.gz','audit268.py'],
        'codex-279-rua-early-return':common+['audit279.py','card279.py','independent279.py'],
        HERE.name:common+['audit280.py','card280.py','independent280.py','fixture280.py','test_panel280.py']}
    for folder,parts in names.items():
        for child in parts:
            p = HERE.parent/folder/child
            yield p,p.relative_to(ROOT).as_posix()


def build(dest):
    files = list(inputs())
    if len({label for _,label in files})!=len(files) or not all(
            p.is_file() and p.resolve()==p and p.is_relative_to(ROOT) for p,_ in files):
        raise ValueError('check input paths')
    with ZipFile(dest,'x') as archive:
        for p,label in sorted(files,key=lambda x:x[1]):
            info = ZipInfo(label,(2000,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            data = p.read_bytes()
            archive.writestr(info,data if p.suffix=='.gz' else data.replace(b'\r\n',b'\n'))
    print(len(files),dest.stat().st_size,sha256(dest.read_bytes()).hexdigest())


if __name__=='__main__':
    build(Path(sys.argv[1]))
