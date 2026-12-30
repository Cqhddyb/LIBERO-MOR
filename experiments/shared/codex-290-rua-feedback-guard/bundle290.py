"""Create an own-data kit or the full offline reader from an explicit allowlist, then test extraction."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SHARED = HERE.parent
sys.path.insert(0,str(HERE))
import tools290 as tools
from tools290 import require,dump,pin,sha,e,frames
import bundle285 as parent


def parts(own_only):
    files = {}
    for k,b in parent.parts().items():
        if not k.startswith(('experiments/shared/','scripts/')) or 'codex-286-' in k:
            continue
        if own_only and not k.endswith(('.py','snapshot.json')):
            continue
        if Path(k).name in ('tools285.py','recount285.py','vla_diag_rua_frame_archive.py'):
            continue
        files[k] = b
    src = {HERE:'exam290.py recount290.py tools290.py test_external290.py test_feedback290.py',
           frames.HERE:'audit289.py',SHARED/'codex-288-rua-handback-window':'audit288.py',
           e.HERE:'exam284.py',e.prior.HERE:'example283.py',e.LOCK.parent:'router8_pin.json',
           ROOT/'scripts':('vla_diag_rua_handback_window.py vla_diag_rua_handback_frames.py '
                           'vla_diag_rua_feedback_guard.py vla_diag_rua_feedback_score.py vla_diag_rua_paired_tools.py')}
    if not own_only:
        src[HERE] += ' dev-2B.json.gz dev-8B.json.gz transfer-2B.json.gz transfer-8B.json.gz card.json test_design290.py'
        src[frames.HERE] += ' pilot.json.gz rest.json.gz card.json'
        src[SHARED/'codex-288-rua-handback-window'] += ' prefixes.json.gz card.json'
        src[e.HERE] += ' gate.json dev.json.gz transfer.json.gz card.json panel.json'
    for folder,names in src.items():
        for n in names.split():
            p = folder/n
            raw = p.read_bytes()
            files[p.relative_to(ROOT).as_posix()] = raw if n.endswith('.gz') else raw.replace(b'\r\n',b'\n')
    files['example283.py'] = files[(e.prior.HERE/'example283.py').relative_to(ROOT).as_posix()]
    guide = (HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')
    intro = ''
    if own_only:
        guide = guide.split(b'## Verify or use the archived panel')[0]
        guide = guide.replace(b'for verification and the fixture',b'for the fixture')
        intro = 'This lightweight ZIP runs only `smoke`, `example` and `own-*`. No archived results.\n\n'
    files['README.md'] = intro.encode()+guide
    files['feedback.py'] = ("import runpy,sys\nfrom pathlib import Path\n"+
        ("if len(sys.argv)>1 and sys.argv[1] not in ('smoke','example','own-images','own-run','own-grade','--help','-h'):\n"
         "    raise SystemExit('Own-data edition. Use the full reader for archived panels.')\n" if own_only else '')+
        "runpy.run_path(str(Path(__file__).resolve().parent/"+repr((HERE/'tools290.py').relative_to(ROOT).as_posix())+
        "),run_name='__main__')\n").encode()
    return files


def build(target,own_only=False):
    files = parts(own_only)
    require(not any(k.endswith(('.npy','.npz','.bin','.safetensors','.png','.jpg','.bddl')) for k in files),
            'unexpected media or command tape')
    with ZipFile(target,'x') as z:
        for k,data in sorted(files.items()):
            info = ZipInfo(k)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,data)
    with TemporaryDirectory() as temp,ZipFile(target) as z:
        require(z.namelist()==sorted(files) and all(z.read(k)==v for k,v in files.items()),'archive drift')
        z.extractall(temp)
        def call(*args,success=True):
            result = subprocess.run([sys.executable,'-I','-S','-B','feedback.py',*args],cwd=temp,
                                    timeout=180,capture_output=True)
            require((result.returncode==0)==success,'unexpected exit: '+result.stderr.decode()[-900:])
            return result.stdout.strip()
        require(b'PASS: synthetic' in call('smoke'),'failed smoke test')
        seal = call('example','demo').split()[-1].decode()
        profile = sha(files['example283.py'])
        run = ['own-run','demo/host.json',seal,profile,'demo/times.zip','trial',sys.executable,'-B','-I','-S','example283.py']
        reply = call(*run).decode()
        grade = ['own-grade','demo/host.json',seal,profile,'trial/answers.json',reply]
        card = json.loads(call(*grade))['decision']
        require(card['queries']==20 and card['references']==24 and card['correct_under_both_menus']['fresh']['instruction']==0,
                'bad fixture results')
        call(*run,success=False)
        call(*grade[:-1],pin('wrong seal'),success=False)
        if not own_only:
            require(call('verify','--json')==dump(tools.read(HERE/'card.json')),'different extracted report')
            broken = Path(temp)/HERE.relative_to(ROOT)/'dev-8B.json.gz'
            doc = tools.read(broken)
            doc['calls'][0]['token_digest'] = pin('changed')
            doc['host'][0]['answer'] = pin(doc['calls'][0])
            broken.write_bytes(gzip.compress(dump(doc)+b'\n',mtime=0))
            call('verify',success=False)
        else:
            call('verify',success=False)
    data = target.read_bytes()
    info = dict(files=len(files),bytes=len(data),sha256=sha(data),own_only=own_only,fixture=pin(card))
    archived = HERE/('own.json' if own_only else 'archive.json')
    if archived.is_file():
        require(info==tools.read(archived),'different archive bytes')
    return info


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('target',type=Path)
    p.add_argument('--own-only',action='store_true')
    a = p.parse_args()
    print(dump(build(a.target,a.own_only)).decode())
