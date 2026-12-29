"""Export the verified four-cell examples and the two standalone scorer modules."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import card266
from card266 import pin, encode, require


def make():
    scripts = HERE.parents[2]/'scripts'
    files = {'README.md':HERE/'portable.md','joint.py':HERE/'portable266.py'}
    for name in ('vla_diag_rua_joint_coverage.py','vla_diag_rua_endpoint_check.py'):
        files[name] = scripts/name
    content = {key:path.read_bytes().replace(b'\r\n',b'\n') for key,path in files.items()}
    config = dict(policy=pin('dummy-worker'),starts=[dict(start=pin('dummy-layout'),initial=['ap','br'])])
    content['example.json'] = (json.dumps(config,sort_keys=True,indent=2)+'\n').encode()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/'inputs'
        for doc in card266.verified(root):
            content[doc['split']+'.json'] = encode(doc)+b'\n'
        for f in root.glob('*.json'):
            content[f.name] = f.read_bytes()
    content['checksums.json'] = encode({k:sha256(v).hexdigest() for k,v in content.items()})+b'\n'
    out = BytesIO()
    with ZipFile(out,'w') as z:
        for name,raw in sorted(content.items()):
            meta = ZipInfo(name)
            meta.create_system = 3
            meta.external_attr = 0o100644<<16
            z.writestr(meta,raw)
    with ZipFile(out,'r') as z:
        require(z.testzip() is None and len(z.namelist())==len(content)==16 and
                {n:z.read(n) for n in z.namelist()}==content,'kit assembly')
    return out.getvalue()


def exercise(blob):
    with TemporaryDirectory() as tmp, ZipFile(BytesIO(blob)) as z:
        root = Path(tmp)
        z.extractall(tmp)
        def invoke(*args,bad=None):
            proc = subprocess.run([sys.executable,'-B','-I','-S','joint.py',*args],cwd=tmp,
                                  capture_output=True,timeout=30)
            if bad:
                require(proc.returncode!=0 and bad in proc.stderr,'expected rejection '+str(bad))
            else:
                require(proc.returncode==0,proc.stderr.decode(errors='replace'))
                return json.loads(proc.stdout)
        baseline = invoke('verify')
        require(len(baseline['archived'])==4 and baseline['external_score'] is None,'wrong example results')
        example = invoke('prepare','example.json','a')
        invoke('prepare','example.json','a',bad=b'FileExistsError')
        require(example==invoke('prepare','example.json','b') and example['registered']==8 and
                example['score'] is None and example['issued']==0, 'unstable example')
        spec = json.loads((root/'example.json').read_bytes())
        (root/'changed.json').write_bytes(encode(dict(spec,policy=pin('other-worker'))))
        require(example['plan']!=invoke('prepare','changed.json','c')['plan'],'policy substitution')
        invoke('commit','a/plan.json','a/blank.json','--pin',example['plan'],bad=b'missing evidence')
        key = 'tray-transfer'
        row = json.loads((root/'transfer.json').read_bytes())['panels']['tray']
        opts = [key+'-plan.json',key+'-records.json','--pin',row['plan']]
        report = invoke('commit',*opts)
        require(report['rows']==64 and report['score'] is None and report['ledger']==row['ledger'],'wrong ledger')
        require(invoke('grade',*opts,'--ledger',report['ledger'])==row,'wrong grades')
        invoke('grade',*opts,'--ledger',pin('wrong'),bad=b'ledger drift')
        records = json.loads((root/opts[1]).read_bytes())
        (root/'short.json').write_bytes(encode([dict(records[0],ticks=279),*records[1:]]))
        invoke('commit',opts[0],'short.json',*opts[2:],bad=b'incomplete execution')
        (root/'partial.json').write_bytes(encode(records[:-1]))
        invoke('commit',opts[0],'partial.json',*opts[2:],bad=b'missing records')
        invoke('commit','a/plan.json',opts[1],*opts[2:],bad=b'unexpected roster')
        (root/opts[1]).write_bytes(b'[]\n')
        invoke('verify',bad=b'changed kit')
        return baseline


if __name__=='__main__':
    require(len(sys.argv)<=2,'optional unused output path only')
    buf = make()
    print(exercise(buf))
    print(len(buf),sha256(buf).hexdigest())
    if len(sys.argv)==2:
        with Path(sys.argv[1]).open('xb') as f:
            f.write(buf)
