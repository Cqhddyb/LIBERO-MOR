"""Build, extract, test and export the offline kit; refuses to overwrite output."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def assemble():
    names = ['card265.py','independent265.py','plan.json','pilot.json','complete.json','card.json']
    files = {n:HERE/n for n in names}
    files.update({'README.md':HERE/'portable.md','verify.py':HERE/'verify265.py'})
    for n in ['experiments/shared/codex-022/bridge_v2.py','scripts/vla_diag_atlas_rua.py',
              'scripts/vla_diag_rua_hybrid.py','scripts/vla_diag_rua_deadline.py','scripts/vla_diag_rua_inflight.py']:
        files[n] = ROOT/n
    content = {n:p.read_bytes().replace(b'\r\n',b'\n') for n,p in files.items()}
    content['scripts/__init__.py'] = b''
    checks = {n:sha256(v).hexdigest() for n,v in content.items()}
    content['checksums.json'] = (json.dumps(checks,separators=(',',':'),sort_keys=True)+'\n').encode()
    buf = BytesIO()
    with zipfile.ZipFile(buf,'w') as out:
        for name,data in sorted(content.items()):
            item = zipfile.ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644<<16
            out.writestr(item,data)
    return buf.getvalue()


def test(blob):
    with TemporaryDirectory() as temp,zipfile.ZipFile(BytesIO(blob)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):
            raise ValueError('archive')
        z.extractall(temp)
        cmd = [sys.executable,'-B','-I']
        base = json.loads(subprocess.check_output(cmd+['-S','verify.py'],cwd=temp,timeout=45))
        active = json.loads(subprocess.check_output(cmd+['verify.py','--synthetic'],cwd=temp,timeout=45))
        if (base!=dict(active,synthetic=None) or base['external_host'] is not None
                or active['synthetic']['ambiguous_pairs']!=24 or base['archived']['policy_calls']!=0):
            raise ValueError('unexpected report')
        (Path(temp)/'card.json').write_bytes(b'{}\n')
        bad = subprocess.run(cmd+['-S','verify.py'],cwd=temp,capture_output=True,timeout=45)
        if not bad.returncode or b'changed kit' not in bad.stderr:
            raise ValueError('tamper control')
        return len(z.namelist())


if __name__=='__main__':
    blob = assemble()
    print(test(blob),len(blob),sha256(blob).hexdigest())
    if len(sys.argv)==2:
        with Path(sys.argv[1]).open('xb') as f:
            f.write(blob)
    elif len(sys.argv)!=1:
        raise ValueError('zero or one unused output name required')
