"""Build a deterministic offline kit and verify it in isolation using temporary synthetic arrays."""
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
SCRIPTS = HERE.parents[2]/'scripts'


def need(ok,message):
    if not ok:
        raise ValueError(message)


def archive():
    content = {}
    for name in ('plan.json','tapes.json','card.json','control.json.gz','pilot.json.gz','independent252.py',
                 'check_transport.py','portable.md','vla_diag_rua_suffix_codec.py','vla_diag_rua_command_codec.py',
                 *(f'shard{k}.json.gz' for k in range(6))):
        src = (SCRIPTS if name.startswith('vla_diag_') else HERE)/name
        need(src.is_file() and src.resolve()==src,'missing or indirect source')
        raw = src.read_bytes()
        content['README.md' if name=='portable.md' else name] = raw if name.endswith('.gz') else raw.replace(b'\r\n',b'\n')
    hashes = {k:sha256(v).hexdigest() for k,v in content.items()}
    content['checksums.json'] = (json.dumps(hashes,sort_keys=True,separators=(',',':'))+'\n').encode()
    data = BytesIO()
    with zipfile.ZipFile(data,'w') as out:
        for k,v in sorted(content.items()):
            entry = zipfile.ZipInfo(k)
            entry.create_system = 3
            entry.external_attr = 0o100644<<16
            out.writestr(entry,v)
    return data.getvalue()


def check(data):
    import numpy as np
    with TemporaryDirectory() as temp, zipfile.ZipFile(BytesIO(data)) as z:
        root = Path(temp)
        need(len(z.namelist())==17 and z.testzip() is None and all(Path(s).name==s for s in z.namelist()),'archive')
        z.extractall(root)

        def run(*args,status=0):
            flags = ['-B','-I']+(['-S'] if not args or args[0]=='verify' else [])
            task = subprocess.run([sys.executable,*flags,'check_transport.py',*args],cwd=root,capture_output=True,timeout=60)
            need(task.returncode==status,'wrong status: '+task.stderr.decode(errors='replace')[-200:])
            return json.loads(task.stdout) if status!=2 else None

        report = run('verify')
        need(report['external_measurement'] is None and report['paired_starts']==63 and
             report['reference']['tbd']['q7']['strict_pairs']['left_only']==2,'bad recount')
        raw = np.linspace(-.98,.98,280*7,dtype='<f4').reshape(280,7)
        raw[130,6] = -0.
        raw[120,0] = -0.
        raw[150,1] = .5
        np.save(root/'r.npy',raw)

        def measure(mode,decoded,applied,status=0,alias=False):
            np.save(root/'d.npy',decoded)
            np.save(root/'a.npy',applied)
            obj = run('measure','--mode',mode,'--requested','r.npy','--decoded','d.npy',
                      '--applied','d.npy' if alias else 'a.npy',status=status)
            if obj is None:
                return None
            x = obj['external_measurement']
            need(obj['reference'] is x['physical_score'] is None and x['codec_matches'] is (status==0),'mixed evidence')
            return x['checks']

        measure('f32',raw,raw)
        for mode,scale in [('q7',7),('q127',127)]:
            alt = raw.copy()
            alt[120:,:6] = [[round(float(x)*scale)/scale for x in row[:6]] for row in raw[120:]]
            measure(mode,alt,alt)
            bad = alt.copy()
            bad[130,-1] = 0.
            x = measure(mode,alt,bad,1)['decoded_to_applied']
            need(x['signed_zero']==x['gripper_changes']==1 and x['first']==dict(tick=131,channel=7),'gripper sign')
            bad = alt.copy()
            bad[119,0] = 0.
            x = measure(mode,bad,alt,1)
            need(x['expected_to_decoded']['prefix_changes']==1 and x['expected_to_applied']['first'] is None,
                 'downstream restoration cannot conceal an upstream error')
            measure(mode,alt[::-1],alt,1)
            measure(mode,alt,alt,2,True)
            measure(mode,alt[:-1],alt,2)
        (root/'card.json').write_bytes(b'{}')
        run('verify',status=2)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out',type=Path)
    target = cli.parse_args().out
    data = archive()
    check(data)
    if target is not None:
        with target.open('xb') as f:
            f.write(data)
    print('17 members',len(data),'bytes',sha256(data).hexdigest())
