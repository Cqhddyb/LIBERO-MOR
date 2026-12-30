"""Reproducible standard-library receiver audit. Explicit file list, extraction and mutation tests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE))
import receiver
from receiver import need


def files(transfer):
    sources = {ROOT/'scripts':['vla_diag_rua_'+k+'.py' for k in
               ('handback_frames','split_repair','split_card','receiver_motion')],
               HERE:['receiver.py','audit294.py','test_audit294.py','test_receiver294.py','pilot.json.gz'],
               HERE.parent/'codex-293-rua-split-repair':['audit293.py','recount293.py','test_card293.py','pilot.json.gz'],
               HERE.parent/'codex-289-rua-handback-frames':['pilot.json.gz'],
               HERE.parent/'codex-288-rua-handback-window':['prefixes.json.gz'],
               HERE.parent/'codex-285-rua-physical-tools':['pilot.json.gz']}
    if transfer:
        sources[HERE.parent/'codex-282-rua-square-swap'] = ['card.json']
        for path,names in sources.items():
            if 'pilot.json.gz' in names:
                names.append('rest.json.gz')
            if path.name.startswith(('codex-293-','codex-294-')):
                names.extend(['card.json','seal'+path.name.split('-')[1]+'.py'])
    parts = {'README.md':(HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')}
    entry = (HERE/'receiver.py').relative_to(ROOT).as_posix()
    parts['receiver.py'] = ('import runpy\nfrom pathlib import Path\nrunpy.run_path(str(Path(__file__).resolve().parent/'
                            +repr(entry)+"),run_name='__main__')\n").encode()
    for folder,names in sources.items():
        for name in names:
            p = folder/name
            raw = p.read_bytes()
            parts[p.relative_to(ROOT).as_posix()] = raw if name.endswith('.gz') else raw.replace(b'\r\n',b'\n')
    return parts


def build(path,transfer):
    parts = files(transfer)
    with ZipFile(path,'x') as pack:
        for name,b in sorted(parts.items()):
            z = ZipInfo(name)
            z.create_system = 3
            z.external_attr = 0o100644<<16
            pack.writestr(z,b)
    with TemporaryDirectory() as folder,ZipFile(path) as z:
        need(sorted(parts)==z.namelist() and all(z.read(k)==v for k,v in parts.items()),'archive mismatch')
        z.extractall(folder)
        def run(*args,ok=True):
            cmd = [sys.executable,'-B','-I','-S','receiver.py',*args]
            p = subprocess.run(cmd,cwd=folder,capture_output=True,timeout=120)
            need((p.returncode==0)==ok,'unexpected command status: '+p.stderr.decode(errors='replace')[-240:])
            return p.stdout
        verify = ['verify']+(['--transfer'] if transfer else [])
        need(json.loads(run(*verify))==receiver.replay(transfer),'different replay counts')
        demo = Path(folder)/'example.json'
        demo.write_bytes(run('example'))
        need(json.loads(run('measure',demo.name))==receiver.evaluate(receiver.example()),'different event steps')
        broken = json.loads(demo.read_bytes())
        broken['container']['fingers'] = '33'
        demo.write_text(json.dumps(broken),encoding='utf8')
        run('measure',demo.name,ok=False)
        record = Path(folder)/HERE.relative_to(ROOT)/('rest.json.gz' if transfer else 'pilot.json.gz')
        record.write_bytes(record.read_bytes()[:-5])
        run(*verify,ok=False)
    raw = path.read_bytes()
    result = dict(files=len(parts),bytes=len(raw),sha256=sha256(raw).hexdigest(),transfer=transfer)
    proof = HERE/('archive.json' if transfer else 'dev_archive_v2.json')
    if proof.exists():
        need(json.loads(proof.read_bytes())==result,'archive digest mismatch')
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--transfer',action='store_true')
    args = cli.parse_args()
    print(json.dumps(build(args.output,args.transfer),sort_keys=True,separators=(',',':')))
