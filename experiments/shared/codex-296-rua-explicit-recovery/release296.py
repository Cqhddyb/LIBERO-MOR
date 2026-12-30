"""Make a deterministic offline release without changing the smaller simulator-only kit."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-295-rua-report-to-repair')]
import bundle295
from audit296 import tools,pin,read,dump,require,x


def parts():
    files = bundle295.parts()
    files['fixed-host.md'] = files.pop('README.md')
    guide = (HERE/'reader.md').read_text(encoding='utf8')
    for name in ('README.md','card.json','portable.md'):
        guide = guide.replace(']('+name+')',']('+(HERE/name).relative_to(ROOT).as_posix()+')')
    files['README.md'] = guide.replace('](../codex-295-rua-report-to-repair/portable.md)','](fixed-host.md)').encode()
    folders = {HERE: ('audit296.py recount296.py score296.py exam296.py table296.py test_panel296.py test_live296.py '
                      'test_audit296.py example296.py bundle296.py portable.md archive.json panel.json card.json '
                      'controls.json dev-2B.json.gz dev-8B.json.gz transfer-2B.json.gz transfer-8B.json.gz'),
               HERE.parent/'codex-287-rua-view-control': 'exam287.py',
               HERE.parent/'codex-292-rua-feedback-controls': 'exam292.py',
               ROOT/'scripts': 'vla_diag_rua_explicit_recovery.py vla_diag_rua_feedback_controls.py vla_diag_rua_view_control.py'}
    for folder, names in folders.items():
        for name in names.split():
            p = folder/name
            data = p.read_bytes()
            files[p.relative_to(ROOT).as_posix()] = data if name.endswith('.gz') else data.replace(b'\r\n',b'\n')
    def link(m):
        title, href = m.groups()
        if href.startswith('#'):
            return m.group(0)
        q = (HERE/href.split('#')[0]).resolve().relative_to(ROOT).as_posix()
        return m.group(0) if q in files else title
    page = (HERE/'README.md').read_text(encoding='utf8')
    files[(HERE/'README.md').relative_to(ROOT).as_posix()] = re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,page).encode()
    for launcher,source in [('recovery','audit296.py'),('rotations','table296.py'),('simulator','example296.py')]:
        rel = (HERE/source).relative_to(ROOT).as_posix()
        files[launcher+'.py'] = ('import runpy\nfrom pathlib import Path\nrunpy.run_path(str(Path(__file__).resolve().parent/'
                                 +repr(rel)+"),run_name='__main__')\n").encode()
    return files


def build(target):
    files = parts()
    with ZipFile(target,'x') as z:
        for name, raw in sorted(files.items()):
            member = ZipInfo(name)
            member.create_system = 3
            member.external_attr = 0o100644<<16
            z.writestr(member,raw)
    with TemporaryDirectory() as tmp, ZipFile(target) as z:
        require(sorted(files)==z.namelist() and all(z.read(k)==v for k,v in files.items()),'incomplete release')
        z.extractall(tmp)
        def call(*args, ok=True):
            p = subprocess.run([sys.executable,'-B','-I','-S',*args],cwd=tmp,capture_output=True,timeout=200)
            require((p.returncode==0)==ok,p.stderr.decode(errors='replace')[-1400:])
            return p.stdout.strip()
        doc = read(HERE/'card.json')
        require(call('recovery.py','verify').endswith(pin(doc).encode()),'changed published scores')
        require(len(call('rotations.py').splitlines())==18,'missing rotation rows')
        require(b'PASS: synthetic' in call('simulator.py'),'simulator example failed')
        # Repackage published decisions as a third-party log. No image access or participant calls.
        for phase in x.PHASES:
            plan = x.plan(phase)
            require(json.loads(call('recovery.py','images',phase))==tools.adapter.expected(plan),'bad image list')
            for peer in x.PEERS:
                participant = pin(['format-test',peer])
                raw = read(HERE/(phase+'-'+peer+'.json.gz'))
                log = dict(tools.adapter.binding(plan,participant),events=[
                    dict(question=c['question'],answer=c['letter'],wait_ns=h['wait_ns'])
                    for c,h in zip(raw['calls'],raw['host'],strict=True)])
                receipt = Path(tmp)/'receipt.json'
                receipt.write_bytes(dump(log)+b'\n')
                command = ('recovery.py','grade',phase,participant,receipt.name,pin(log))
                result = json.loads(call(*command))
                public = doc[phase][peer]
                expected = deepcopy(public['card'])
                for v in expected['views'].values():
                    for menu in v['menus']:
                        del menu['selected_forward']
                require(result['decision']==expected and result['contrasts']==public['contrasts'] and
                        result['host_wait_ns']==public['timing']['host_wait']['total_ns'] and
                        not result['initial_selection_available'],'external reader disagreement')
        log['events'][0]['wait_ns'] += 1
        receipt.write_bytes(dump(log))
        call(*command,ok=False)
        damaged = Path(tmp)/(HERE/'transfer-8B.json.gz').relative_to(ROOT)
        damaged.write_bytes(damaged.read_bytes()[:-8])
        call('recovery.py','verify',ok=False)
    raw = target.read_bytes()
    result = dict(files=len(files),bytes=len(raw),sha256=sha256(raw).hexdigest(),card=pin(read(HERE/'card.json')))
    if (HERE/'release.json').exists():
        require(result==read(HERE/'release.json'),'release mismatch')
    return result


if __name__=='__main__':
    print(dump(build(Path(sys.argv[1]))).decode())
