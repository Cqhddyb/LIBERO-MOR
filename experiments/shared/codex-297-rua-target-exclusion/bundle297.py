"""Build a byte-reproducible, no-model, no-simulator scoring archive and test it after extraction."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan297 as p
from plan297 import HERE, need


def bundle(output):
    roster = {p.SCRIPTS:['vla_diag_'+k+'.py' for k in ('atlas','sampled_visibility','target_pairs','supervision',
                                                       'rua_target_switch')],
              p.PARENT:['bank_audit.py','sightlines.json'],
              HERE:['plan297.py','score297.py','choices297.py','read297.py','missing297.py','exposure297.py',
                    'test_score297.py','test_choices297.py','test_read297.py','test_exposure297.py',
                    'coverage.json','visibility-stop.json','train-views.json','exposure.json','fit.json',
                    'partial-choices.json','train-events.json.gz','partial-events.json.gz','card.json']}
    rel = HERE.relative_to(HERE.parents[2]).as_posix()
    wrapper = 'from pathlib import Path\nimport runpy\nrunpy.run_path(str(Path(__file__).resolve().parent/'+repr(rel+'/score297.py')+'),run_name="__main__")\n'
    files = {'README.md':(HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n'),'score.py':wrapper.encode()}
    for base,names in roster.items():
        for name in names:
            f = base/name
            b = f.read_bytes()
            files[f.relative_to(HERE.parents[2]).as_posix()] = b if name.endswith('.gz') else b.replace(b'\r\n',b'\n')
    with ZipFile(output,'x') as z:
        for name,data in sorted(files.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644<<16
            z.writestr(entry,data)
    with TemporaryDirectory() as tmp,ZipFile(output) as z:
        need(z.namelist()==sorted(files) and all(z.read(n)==b for n,b in files.items()),'archive changed')
        z.extractall(tmp)
        def run(*args,ok=True):
            res = subprocess.run([sys.executable,'-B','-I','-S',*args],cwd=tmp,capture_output=True,timeout=90)
            need((res.returncode==0)==ok,'bad exit: '+res.stderr.decode(errors='replace')[-300:])
            return res.stdout
        run('score.py','verify')
        run('-m','unittest','discover','-s',rel)
        run('score.py','template','answers.json')
        out = json.loads(run('score.py','grade','answers.json'))['all']['singles']
        need(out['invalid']==90 and out['missing']==6 and not out['counts']['strict'],'bad control')
        f = Path(tmp)/'answers.json'
        items = json.loads(f.read_bytes())
        items.popitem()
        f.write_bytes(p.encode(items))
        run('score.py','grade','answers.json',ok=False)
        f = Path(tmp)/rel/'partial-events.json.gz'
        f.write_bytes(f.read_bytes()[:-4])
        run('score.py','verify',ok=False)
    raw = output.read_bytes()
    result = dict(files=len(files),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    if (HERE/'archive.json').exists():
        need(p.read(HERE/'archive.json')==result,'archive digest mismatch')
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output',type=Path)
    print(p.encode(bundle(ap.parse_args().output)).decode())
