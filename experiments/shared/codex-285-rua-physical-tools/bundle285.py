"""Portable physical-attribution audit and adapter for sealed RUA decisions. No frames or weights."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE))
import tools285 as entry
import bundle283 as base
from tools285 import pin,dump,require,read,router


def parts():
    files = base.parts()
    files['router-guide.md'] = files.pop('README.md')
    other = HERE.parent/'codex-286-rua-frame-archive'
    src = {HERE:'tools285.py audit285.py recount285.py pilot.json.gz rest.json.gz card.json',
           HERE.parent/'codex-270-atlas-destination-square':'plan.json.gz pilot.json rest.json.gz independent270.py',
           HERE.parent/'codex-267-atlas-tabletop-witness':'plan.json.gz pilot.json rest.json.gz card.json independent267.py',
           other:'frames286.py audit286.py dev.json transfer.json card.json',
           ROOT/'scripts':('vla_diag_rua_frame_archive.py vla_diag_rua_physical_tools.py '
                           'vla_diag_destination_square_audit.py')}
    for folder,names in src.items():
        for name in names.split():
            p = folder/name
            data = p.read_bytes()
            files[p.relative_to(ROOT).as_posix()] = data if name.endswith('.gz') else data.replace(b'\r\n',b'\n')
    for short,p in [('physical',HERE/'tools285.py'),('recount',HERE/'recount285.py'),
                    ('frames',other/'frames286.py'),('fault',other/'audit286.py')]:
        files[short+'.py'] = ("import runpy\nfrom pathlib import Path\nrunpy.run_path(str(Path(__file__).resolve().parent/"
                             +repr(p.relative_to(ROOT).as_posix())+"),run_name='__main__')\n").encode()
    files['README.md'] = (HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')
    return files


def build(target):
    expected = entry.verify()
    files = parts()
    with ZipFile(target,'x') as z:
        for k,b in sorted(files.items()):
            info = ZipInfo(k)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,b)
    with TemporaryDirectory() as temp,ZipFile(target) as z:
        require(z.namelist()==sorted(files) and all(z.read(k)==b for k,b in files.items()),'invalid archive')
        z.extractall(temp)
        def call(*args):
            return subprocess.run([sys.executable,'-B','-I','-S',*args],cwd=temp,timeout=100,capture_output=True)
        q = call('physical.py','verify','--json')
        require(q.returncode==0 and q.stdout.strip()==dump(expected),'extraction failed')
        require(call('recount.py').returncode==0 and call('fault.py').returncode==0,'independent count failed')
        # A synthetic external ledger: no participant, simulator or image access.
        plan,refs = router.exam.panels()['dev']
        key = pin('fixture-only')
        doc = dict(router.binding(plan,key),events=[dict(question=r['key'],answer='INVALID',wait_ns=1)
                                                  for r in plan['requests']])
        f = Path(temp)/'synthetic.json'
        f.write_bytes(dump(doc))
        cli = ['physical.py','grade','dev',key,f.name,pin(doc)]
        result = call(*cli)
        import json
        require(result.returncode==0 and json.loads(result.stdout)['offline']['menus']['forward']['real']
                ['total']['invalid']==2*len(refs),'wrong external count')
        doc['events'][0]['answer'] = 'A'
        f.write_bytes(dump(doc))
        require(call(*cli).returncode!=0,'accepted changed decisions')
        altered = Path(temp)/HERE.relative_to(ROOT)/'pilot.json.gz'
        case = read(altered)
        case[0]['physical']['sim_us'] -= 1
        import gzip
        altered.write_bytes(gzip.compress(dump(case)+b'\n',mtime=0))
        require(call('physical.py','verify').returncode!=0,'accepted changed physics')
    data = target.read_bytes()
    meta = dict(files=len(files),bytes=len(data),sha256=router.sha(data),card=pin(expected))
    if (HERE/'archive.json').exists():
        require(read(HERE/'archive.json')==meta,'different archive')
    return meta


if __name__=='__main__':
    print(dump(build(Path(sys.argv[1]))).decode())
