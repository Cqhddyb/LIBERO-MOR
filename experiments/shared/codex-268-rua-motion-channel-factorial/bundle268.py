"""Build a deterministic public-only channel kit, verify it outside the checkout and test failure modes."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from channels import CURRENT,PREVIOUS,need
from test_channels268 import sample


def archive():
    scripts = HERE.parents[2]/'scripts'
    old = HERE.parent/PREVIOUS
    inputs = {'channels.py':HERE/'channels.py','README.md':HERE/'portable.md'}
    for filename in ('vla_diag_rua_axis_codec.py','vla_diag_rua_command_codec.py'):
        inputs[filename] = scripts/filename
    for filename in ('plan.json.gz','pilot.json.gz','rest.json.gz','card.json','independent268.py'):
        inputs[CURRENT+'/'+filename] = HERE/filename
    for filename in ('plan.json','tapes.json','card.json','independent252.py','check_transport.py','control.json.gz',
                     'pilot.json.gz',*(f'shard{i}.json.gz' for i in range(6))):
        inputs[PREVIOUS+'/'+filename] = old/filename
    content = {}
    for k,path in inputs.items():
        need(path.is_file() and path.resolve()==path,'missing or linked evidence')
        raw = path.read_bytes()
        content[k] = raw if k.endswith('.gz') else raw.replace(b'\r\n',b'\n')
    hashes = {k:sha256(v).hexdigest() for k,v in content.items()}
    content['checksums.json'] = json.dumps(hashes,sort_keys=True,separators=(',',':')).encode()+b'\n'
    data = BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        for k,v in sorted(content.items()):
            entry = zipfile.ZipInfo(k)
            entry.create_system = 3
            entry.external_attr = 0o100644<<16
            z.writestr(entry,v)
    return data.getvalue()


def check(data):
    import numpy as np
    with TemporaryDirectory() as temp,zipfile.ZipFile(BytesIO(data)) as z:
        root = Path(temp)
        need(len(z.namelist())==len(set(z.namelist()))==23 and z.testzip() is None,'unexpected archive')
        z.extractall(root)

        def run(*args,status=0):
            flags = ['-B','-I']+(['-S'] if args[0]=='verify' else [])
            proc = subprocess.run([sys.executable,*flags,'channels.py',*args],cwd=root,capture_output=True,timeout=45)
            need(proc.returncode==status,'wrong result: '+proc.stderr.decode(errors='replace')[-200:])
            if status==2:
                need(not proc.stdout and b'No result:' in proc.stderr,'invalid evidence silently accepted')
                return None
            return json.loads(proc.stdout)

        result = run('verify')
        need(result['external'] is None and result['paired_starts']==63 and
             result['reference']['tbd']['q7']['changes']['both']==dict(loss=2,gain=2),'reference drift')
        work = root/'synthetic'
        work.mkdir()
        args = ('measure','synthetic','--mode','q7')
        run(*args,status=2)
        sample(work,'q7')
        check_ = run(*args)
        need(check_['reference'] is None and check_['external']['physical_score'] is None and
             check_['external']['distinguishable_tapes']==4,'invalid measurement identity')
        run(*args[:-1],'q127',status=1)
        path = work/'xyz_applied.npy'
        y = np.load(path,allow_pickle=False)
        y[129,-1] = 0.
        np.save(path,y,allow_pickle=False)
        diff = run(*args,status=1)['external']['arms']['xyz']['checks']['decoded_to_applied']
        need(diff['signed_zero']==1 and diff['first']==dict(tick=130,channel=7),'signed zero lost')
        with path.open('ab') as stream:
            stream.write(b'!')
        run(*args,status=2)
        sample(work,'q7')
        patch = root/CURRENT/'card.json'
        with patch.open('ab') as stream:
            stream.write(b' ')
        run('verify',status=2)
        run(*args,status=2)
        return result['card']


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    path = cli.parse_args().output
    need(not path.exists() and not path.is_symlink(),'refusing to replace a package')
    blob = archive()
    print('card',check(blob))
    with path.open('xb') as f:
        f.write(blob)
    print('zip',len(blob),sha256(blob).hexdigest())
