"""A single offline reader for a supervisory report, a measured intervention and a host's new log."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-294-rua-receiver-motion')]
from audit295 import exam,tools,pin,read,dump,require
import bundle290
import bundle294


def parts():
    data = bundle290.parts(False)
    data['feedback-guide.md'] = data.pop('README.md')
    motion = bundle294.files(False)
    data['receiver-guide.md'] = motion.pop('README.md')
    for name,b in motion.items():
        require(data.setdefault(name,b)==b,'artifact collision')
    data['README.md'] = (HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')
    for kind,folder in [('feedback','codex-290-rua-feedback-guard'),('receiver','codex-294-rua-receiver-motion')]:
        data['README.md'] = data['README.md'].replace(('../'+folder+'/portable.md').encode(),(kind+'-guide.md').encode())
    source = {HERE:'audit295.py recount295.py card.json test_host295.py',
              HERE.parent/'codex-291-rua-delegation-chain':'audit291.py recount291.py card.json',
              HERE.parent/'codex-293-rua-split-repair':'rest.json.gz card.json seal293.py',
              HERE.parent/'codex-282-rua-square-swap':'card.json',
              ROOT/'scripts':'vla_diag_rua_report_repair.py vla_diag_rua_delegation_chain.py'}
    for directory,names in source.items():
        for name in names.split():
            p = directory/name
            raw = p.read_bytes()
            b = raw if name.endswith('.gz') else raw.replace(b'\r\n',b'\n')
            require(data.setdefault(p.relative_to(ROOT).as_posix(),b)==b,'source mismatch')
    target = repr((HERE/'audit295.py').relative_to(ROOT).as_posix())
    data['host.py'] = ('import runpy\nfrom pathlib import Path\nrunpy.run_path(str(Path(__file__).resolve().parent/'
                       +target+"),run_name='__main__')\n").encode()
    return data


def build(target):
    data = parts()
    with ZipFile(target,'x') as z:
        for name,b in sorted(data.items()):
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644<<16
            z.writestr(item,b)
    with TemporaryDirectory() as temp,ZipFile(target) as z:
        require(sorted(data)==z.namelist() and all(z.read(k)==b for k,b in data.items()),'incomplete archive')
        z.extractall(temp)
        def call(*args,ok=True):
            p = subprocess.run([sys.executable,'-B','-I','-S',*args],capture_output=True,cwd=temp,timeout=200)
            require((p.returncode==0)==ok,p.stderr.decode(errors='replace')[-800:])
            return p.stdout.strip()
        require(call('host.py','verify','--json')==dump(read(HERE/'card.json')),'different card after extraction')
        require(json.loads(call('receiver.py','verify'))['pilot']['replays']==16,'different motion audit')
        require(b'PASS: synthetic' in call('feedback.py','smoke'),'worker test failed')
        spec = exam.plan('dev')
        name = pin('invalid-external-coverage-fixture')
        doc = dict(tools.adapter.binding(spec,name),events=[dict(question=v['key'],answer='INVALID',wait_ns=1)
                                                            for v in spec['requests']])
        sample = Path(temp)/'test.json'
        sample.write_bytes(dump(doc))
        cmd = ('host.py','grade','dev',name,sample.name,pin(doc))
        outcome = json.loads(call(*cmd))['forced']['forward']['fresh']
        require(outcome['n']==outcome['actions']['invalid']==16 and outcome['strict']['host_credit']==0,
                'invalid responses received credit')
        doc['events'][0]['answer'] = 'A'
        sample.write_bytes(dump(doc))
        call(*cmd,ok=False)
        damaged = Path(temp)/(HERE.parent/'codex-293-rua-split-repair'/'rest.json.gz').relative_to(ROOT)
        damaged.write_bytes(damaged.read_bytes()[:-10])
        call('host.py','verify',ok=False)
    raw = target.read_bytes()
    result = dict(files=len(data),bytes=len(raw),sha256=sha256(raw).hexdigest(),credit=pin(read(HERE/'card.json')))
    if (HERE/'archive.json').exists():
        require(result==read(HERE/'archive.json'),'published archive mismatch')
    return result


if __name__=='__main__':
    print(dump(build(Path(sys.argv[1]))).decode())
