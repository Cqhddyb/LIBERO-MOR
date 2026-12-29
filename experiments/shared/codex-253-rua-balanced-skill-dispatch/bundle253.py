"""Build and exercise a small, deterministic, dependency-free selector kit."""
import argparse
import gzip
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
FIRST = HERE.parent/'codex-250-rua-target-transfer'
SECOND = HERE.parent/'codex-251-rua-anonymous-skill-choice'
COMMON = 'gate.json pilot.json rest.json.gz answers.json.gz selection.json card.json'
FILES = {ROOT/'scripts':'vla_diag_rua_transfer.py vla_diag_rua_skill_choice.py vla_diag_rua_skill_card.py '
                       'vla_diag_rua_binding.py vla_diag_rua_binding_card.py',
         FIRST:'plan.json choices.json outcomes.json.gz independent250.py',
         SECOND:COMMON+' independent251.py source.json schedule.json',
         HERE:COMMON+' independent253.py dual2.json.gz dual8.json.gz'}


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def body(p):
    require(p.is_file() and p.resolve()==p and p.is_relative_to(ROOT),'indirect file')
    b = p.read_bytes()
    return b if p.suffix=='.gz' else b.replace(b'\r\n',b'\n')


def archive():
    items = {(folder/name).relative_to(ROOT).as_posix():body(folder/name)
             for folder,names in FILES.items() for name in names.split()}
    items.update({'check_dispatch.py':body(HERE/'check_dispatch.py'),'README.md':body(HERE/'portable.md')})
    entries = {k:sha256(v).hexdigest() for k,v in items.items()}
    items['checksums.json'] = (json.dumps(entries,sort_keys=True,separators=(',',':'))+'\n').encode()
    buffer = BytesIO()
    with zipfile.ZipFile(buffer,'w') as z:
        for path,data in sorted(items.items()):
            info = zipfile.ZipInfo(path)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,data)
    return buffer.getvalue()


def exercise(data):
    with TemporaryDirectory() as tmp,zipfile.ZipFile(BytesIO(data)) as z:
        root = Path(tmp)
        require(z.testzip() is None and z.namelist()==sorted(set(z.namelist())),'corrupt archive')
        z.extractall(root)
        def run(*args,reject=False):
            cmd = [sys.executable,'-B','-I','-S','check_dispatch.py',*args]
            job = subprocess.run(cmd,cwd=root,capture_output=True,timeout=60)
            require(job.returncode==(1 if reject else 0),job.stderr.decode(errors='replace')[-500:] or 'wrong exit')
            return None if reject else json.loads(job.stdout)
        verified = run('verify')
        require(verified['external_score'] is None and verified['opportunities']==dict(requests=248,both=5,
                neither=181,only_left=3,only_right=59,fixed_left=8,fixed_right=64,oracle=67,
                max_gain_over_better_fixed=3),'wrong sample scope')
        export = ('questions','--out','visible.jsonl')
        require(run(*export)['unique']==1366,'incorrect question count')
        raw = (root/'visible.jsonl').read_bytes()
        run(*export,reject=True)
        require(raw==(root/'visible.jsonl').read_bytes() and all(set(json.loads(line))=={'text'} for line in raw.splitlines()),
                'worker input exposure or replacement')
        expected = json.loads(body(HERE/'card.json'))['workers']
        for folder,label in [(HERE,'old'),(SECOND,'new')]:
            original = json.loads(gzip.decompress(body(folder/'answers.json.gz')))
            require([sha256(line).hexdigest() for line in raw.splitlines()]==[x['question'] for x in original['calls']],
                    'question stream differs')
            answers = root/'answers.json'
            decisions = root/(label+'.json')
            answers.write_text(json.dumps(original),encoding='utf8')
            inputs = ('--worker',original['worker'],'--answers',str(answers))
            lock = run('freeze',*inputs,'--out',str(decisions))
            require(lock['external_score'] is None and lock['cost']==expected[label]['total'],'early grade or cost')
            run('freeze',*inputs,'--out',str(decisions),reject=True)
            grade = ('grade',*inputs,'--decisions',str(decisions),'--locked',lock['decision_digest'])
            result = run(*grade)
            require(result['external_score']==expected[label] and result['opportunities']==verified['opportunities'],
                    'different external result')
            run(*grade[:-1],'a'*64,reject=True)
            original['calls'][0]['logits'][0]+=1
            answers.write_text(json.dumps(original),encoding='utf8')
            run(*grade,reject=True)
            original['calls'][0]['logits'][0]-=1
            answers.write_text(json.dumps(original),encoding='utf8')
            decisions.write_bytes(b'{}')
            run(*grade,reject=True)
            original['calls'][-1]=original['calls'][0]
            answers.write_text(json.dumps(original),encoding='utf8')
            run('freeze',*inputs,'--out','invalid.json',reject=True)
            require(not (root/'invalid.json').exists(),'partial commitment')
        path = root/FIRST.relative_to(ROOT)/'outcomes.json.gz'
        path.rename(root/'absent.gz')
        run('verify',reject=True)
        path.write_bytes(gzip.compress(b'{}',mtime=0))
        run('verify',reject=True)
        return len(z.namelist())


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path)
    output = ap.parse_args().out
    data = archive()
    n = exercise(data)
    if output:
        with output.open('xb') as f:
            f.write(data)
    print(n,'members;',len(data),'bytes;',sha256(data).hexdigest())
