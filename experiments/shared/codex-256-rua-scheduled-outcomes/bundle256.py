"""Build the offline RUA scheduled-outcome kit. Verify without repository imports or site packages."""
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


def require(ok,message):
    if not ok:
        raise ValueError(message)


def archive():
    members = {}
    for name in ('independent256.py','check_scheduled.py','test_scheduled256.py','portable.md',
                 'vla_diag_rua_scheduled.py','vla_diag_rua_timed.py','vla_diag_rua_completion.py',
                 *(f'{split}-{kind}.json' for split in ('development','transfer') for kind in ('plan','ledger','card'))):
        path = (SCRIPTS if name.startswith('vla_diag_') else HERE)/name
        require(path.is_file() and not path.is_symlink(),'invalid member')
        members[name] = path.read_bytes().replace(b'\r\n',b'\n')
    members['SHA256SUMS'] = ''.join(f'{sha256(data).hexdigest()}  {name}\n'
                                   for name,data in sorted(members.items())).encode()
    data = BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        for name,payload in sorted(members.items()):
            entry = zipfile.ZipInfo(name,(2026,12,29,0,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry,payload)
    return data.getvalue()


def check(data):
    with TemporaryDirectory() as temp, zipfile.ZipFile(BytesIO(data)) as z:
        root = Path(temp)
        require(len(z.namelist()) == 14 and z.testzip() is None and
                all(Path(s).name == s for s in z.namelist()),'not a flat archive')
        z.extractall(root)
        for line in (root/'SHA256SUMS').read_text().splitlines():
            pin,name = line.split('  ')
            require(sha256((root/name).read_bytes()).hexdigest()==pin,'member digest')
        def run(*args,status=0):
            cmd = [sys.executable,'-B','-I','-S','check_scheduled.py',*args]
            t = subprocess.run(cmd,cwd=root,capture_output=True,timeout=30)
            require(t.returncode == status,t.stderr.decode(errors='replace')[-240:])
            if not status:
                return json.loads(t.stdout)
            require(not t.stdout,'partial report on invalid evidence')
        built_in = run('verify')
        require(built_in['external'] is None and built_in['reference']['transfer']['physical']['net'] == [0,2],
                'bad reference')
        for split in ('development','transfer'):
            p,l = split+'-plan.json',split+'-ledger.json'
            plan_pin = run('plan',p)['plan_pin']
            ledger_pin = run('ledger',l)['ledger_pin']
            def grade(path, pin, status=0):
                return run('grade',p,path,'--plan-pin',plan_pin,'--ledger-pin',pin,status=status)
            new = grade(l,ledger_pin)
            require(new['reference'] is None and new['external'] == json.loads((root/f'{split}-card.json').read_bytes()),
                    'reference mixed into caller data')
            bad = json.loads((root/l).read_bytes())
            bad['rows'].pop()
            (root/'bad.json').write_text(json.dumps(bad),encoding='utf8')
            grade('bad.json',ledger_pin,2)
            grade('bad.json',run('ledger','bad.json')['ledger_pin'],2)
        subprocess.run([sys.executable,'-B','-S','-m','unittest','discover','-s','.'],cwd=root,check=True,timeout=30)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    args = ap.parse_args()
    blob = archive()
    check(blob)
    with args.out.open('xb') as out:
        out.write(blob)
    print(len(blob),sha256(blob).hexdigest())
