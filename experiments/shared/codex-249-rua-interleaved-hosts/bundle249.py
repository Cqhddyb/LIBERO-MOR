"""Build an offline host kit from a small explicit file list. Do not replace existing ZIPs."""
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
ROOT = HERE.parents[2]
OLDER = HERE.parent/'codex-248-rua-camera-conformance'
sys.path.insert(0,str(OLDER))
from bundle248 import GROUPS, content


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def assemble():
    members = {f'{d}/{name}':content(ROOT/d/name) for d,items in GROUPS.items() for name in items.split()}
    for base,items in ((ROOT/'scripts',['vla_diag_rua_interleaved.py','vla_diag_rua_gripper.py']),
                       (OLDER,['fairness248.py']), (HERE,['reference.json','test_interleaved.py'])):
        for item in items:
            p = base/item
            members[p.relative_to(ROOT).as_posix()] = content(p)
    members.update({'check_host.py':content(HERE/'check_host.py'),'README.md':content(HERE/'portable.md'),
                    'camera.md':content(OLDER/'portable.md'),'scripts/__init__.py':b''})
    # camera.md also documents the original camera-only command. Ship that entry point too.
    members['verify.py'] = content(OLDER/'verify248.py')
    checks = {k:sha256(v).hexdigest() for k,v in members.items()}
    members['checksums.json'] = (json.dumps(checks,sort_keys=True,separators=(',',':'))+'\n').encode()
    out = BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for key,body in sorted(members.items()):
            info = zipfile.ZipInfo(key)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,body)
    return out.getvalue()


def exercise(data):
    with TemporaryDirectory() as tmp,zipfile.ZipFile(BytesIO(data)) as z:
        root = Path(tmp)
        check(z.testzip() is None and z.namelist()==sorted(set(z.namelist())),'bad ZIP directory')
        z.extractall(root)
        def call(*args,expect=0,synthetic=False):
            command = [sys.executable,'-B','-I']+([] if synthetic else ['-S'])
            cp = subprocess.run([*command,*args],cwd=root,capture_output=True,timeout=90)
            check(cp.returncode==expect,cp.stderr.decode(errors='replace')[-1000:] or 'wrong exit code')
            return json.loads(cp.stdout) if cp.stdout else None
        base = call('check_host.py')
        check(all(base[k] is None for k in ('supplied_writer_measurements','external_host_test','reference_services',
                                            'model_score')),'unexpected credit')
        services = call('check_host.py','--synthetic',synthetic=True)
        check(services['reference_services'] and dict(services,reference_services=None)==base,'inconsistent report')
        probes = call('scripts/vla_diag_rua_gripper.py')
        packets = probes['requests']
        # Explicit synthetic fixture; never a claim about an external codec.
        item = dict(units='signed_close',wire=packets,backend=packets)
        doc = dict(schema=probes['schema'],direct=item,skill=item)
        path = root/'fixture.json'
        path.write_text(json.dumps(doc),encoding='utf8')
        command = ('check_host.py','--measurements','fixture.json')
        check(call(*command)['supplied_writer_measurements']['passed'],'valid signed writer rejected')
        wrong = [row[:-1]+[-row[-1]] for row in packets]
        path.write_text(json.dumps(dict(doc,skill=dict(item,wire=wrong))),encoding='utf8')
        bad = call(*command,expect=1)['supplied_writer_measurements']
        check(not bad['passed'] and not bad['disagreements']['direct'] and len(bad['disagreements']['skill'])==4,
              'wrong gripper convention not localized')
        receipt = root/HERE.relative_to(ROOT)/'reference.json'
        saved = receipt.with_suffix('.saved')
        receipt.rename(saved)
        call('check_host.py',expect=1)
        receipt.write_bytes(b'[]\n')
        call('check_host.py',expect=1)
        # Even if an index was regenerated, an incompatible motion receipt must not be accepted.
        index = root/'checksums.json'
        files = json.loads(index.read_bytes())
        files[receipt.relative_to(root).as_posix()] = sha256(receipt.read_bytes()).hexdigest()
        index.write_text(json.dumps(files),encoding='utf8')
        call('check_host.py','--synthetic',expect=1,synthetic=True)
        return len(z.namelist())


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path)
    args = parser.parse_args()
    archive = assemble()
    size = exercise(archive)
    if args.out:
        with args.out.open('xb') as stream:
            stream.write(archive)
    print(size,'files;',len(archive),'bytes;',sha256(archive).hexdigest())
