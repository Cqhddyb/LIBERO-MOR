"""Export the previously verified ordered-skill logs, not raw actions, model files or host paths."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import card271 as card
from card271 import api, require
import export195
import independent271


def archive():
    ref = card.read(HERE/'first.json')
    require(card.digest(ref)==independent271.verify(),'different published card')
    plan,rows,source = export195.transfer()
    pin = card.digest(plan)
    export195.align(api.paired.score(plan,pin,rows),source)
    result = api.score(plan,pin,rows)
    require(result==ref['ordered']['result'],'different observation set')
    data = {'README.md':(HERE/'portable.md').read_bytes(),
            'learned/plan.json':api.paired.encode(plan)+b'\n',
            'learned/returns.json':api.paired.encode(rows)+b'\n',
            'expected.json':api.paired.encode(result)+b'\n'}
    for name in ['vla_diag_rua_retention.py','vla_diag_rua_subgoal_cache.py']:
        data[name] = (HERE.parents[2]/'scripts'/name).read_bytes()
    out = io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,raw in sorted(data.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info,raw.replace(b'\r\n',b'\n'))
    return out.getvalue()


def verify(blob):
    with tempfile.TemporaryDirectory() as d,zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(z.testzip() is None and len(set(z.namelist()))==len(z.namelist())==6,'unexpected package')
        z.extractall(d)
        base = Path(d)
        def call(*args,valid=True):
            r = subprocess.run([sys.executable,'-B','-I','-S',*args],cwd=d,capture_output=True,timeout=25)
            require((r.returncode==0)==valid and (valid or not r.stdout),'wrong portable response')
            return r.stdout.strip().decode()
        tool = 'vla_diag_rua_subgoal_cache.py'
        other = 'vla_diag_rua_retention.py'
        expected = card.read(base/'expected.json')
        pin = expected['plan']
        require(json.loads(call(tool,'learned','--pin',pin))==expected,'standalone mismatch')
        require(json.loads(call(other,'score','learned','--pin',pin))['submitted']==expected['submitted'],
                'different submissions')
        toy = call(other,'demo','example')
        score = json.loads(call(tool,'example','--pin',toy))
        require(all(v['fp']==1 for v in score['by_order']['all']['rules'].values()),'missed synthetic failure')
        call(tool,'learned','--pin',toy,valid=False)
        (base/'learned/returns.json').write_bytes(b'[]')
        call(tool,'learned','--pin',pin,valid=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target',type=Path,nargs='?')
    args = parser.parse_args()
    blob = archive()
    verify(blob)
    if args.target:
        with args.target.open('xb') as out:
            out.write(blob)
    print(len(blob),hashlib.sha256(blob).hexdigest())
