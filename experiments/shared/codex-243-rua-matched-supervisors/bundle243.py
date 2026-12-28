"""Build and verify an allow-listed offline hand-back example, not a policy runtime."""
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
FILES = {
    'codex-200-rua-three-way-delegation':'first_answers.json other_answers.json.gz',
    'codex-201-rua-outcome-blind-holds':'plan.json screened.json',
    'codex-202-rua-matched-retry':'plan.json',
    'codex-232-rua-conditioned-delegation':'pilot.json rest.json.gz',
    'codex-235-rua-tool-order-balance':'independent235.py 2b-actions.json 2b-pilot.json 2b-rest.json.gz 8b-actions.json 8b-pilot.json 8b-rest.json.gz',
    'codex-237-rua-unselected-delegation':'independent237.py actions.json.gz packets.json plan.json pilot.json rest.json.gz',
    'codex-243-rua-matched-supervisors':'independent243.py recount243.py actions.json.gz plan.json pilot.json rest.json.gz bindings.json comparison.json',
}
MODULES = ('jsonl','return_check','return_action','return_custom','action_panel','crossover','delegation',
           'tool_orders','order_balance','unselected','matched_choices')


def content(p):
    raw = p.read_bytes()
    return raw if p.suffix=='.gz' else raw.replace(b'\r\n',b'\n')


def build():
    files = {folder+'/'+name:content(HERE.parent/folder/name) for folder,names in FILES.items() for name in names.split()}
    for m in MODULES:
        path = SCRIPTS/f'vla_diag_rua_{m}.py'
        files['scripts/'+path.name] = content(path)
    files.update({'README.md':content(HERE/'portable.md'),'verify243.py':content(HERE/'verify243.py')})
    checks = {k:sha256(v).hexdigest() for k,v in files.items()}
    files['checksums.json'] = (json.dumps(checks,sort_keys=True,separators=(',',':'))+'\n').encode()
    output = BytesIO()
    with zipfile.ZipFile(output,'w') as z:
        for name in sorted(files):
            item = zipfile.ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644<<16
            z.writestr(item,files[name])
    data = output.getvalue()
    with TemporaryDirectory() as tmp, zipfile.ZipFile(BytesIO(data)) as z:
        if z.testzip() or z.namelist()!=sorted(files):
            raise ValueError('archive contents changed')
        z.extractall(tmp)
        subprocess.run([sys.executable,'-B','-I','-S','verify243.py'],cwd=tmp,check=True)
    return data


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,help='new path only; without this flag, verify and print hashes')
    args = p.parse_args()
    raw = build()
    if args.out:
        with args.out.open('xb') as f:
            f.write(raw)
    print('ZIP SHA-256',sha256(raw).hexdigest(),len(raw),'bytes')
