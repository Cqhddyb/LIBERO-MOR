"""Build and verify the portable role-pair scorer; no user code or external archives are loaded."""
import argparse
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
import check_roles502 as bridge
from check_roles502 import need, pin, read

SCORER = 'vla_diag_rua_role_pairs.py'
DEMO = ('e052ca588895eb96e888c5d9d1e7e663befa269df5f34e8a20e10a57074a437a',
        'a8ad456e614bf0b64ca6253ba33119b5cd628c7c6aaf498d31759bbca0b82cf2')
SELF_TEST = '''"""Verify the demonstration and four archived decisions-only ledgers."""
from pathlib import Path
import sys
here = Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import vla_diag_rua_role_pairs as r

doc = r.read(here/'pins.json')
r.need(r.pin(doc)=='40c5440854937e1473fa09acf11d3c3ce02c6e7174c4f35ed2ec0f8ddc5bba4c','changed release')
for name,case in doc['arms'].items():
    p = r.read(here/(name+'.plan.json'))
    ledger = r.read(here/(name+'.answers.json'))
    answer = r.score(p,case['plan'],ledger,case['seal'])
    r.need(r.pin(answer)==case['report'] and answer['physical_score'] is None, 'changed report')
    print(name,r.compact(answer))
print('4 decision ledgers verified. No simulation or training.')
'''


def payload():
    with TemporaryDirectory() as tmp:
        out = Path(tmp)/'audit'
        results = bridge.verify(out)
        need(read(HERE/'comparison.json')==results,'different real projection')
        files = {f.name:f.read_bytes() for f in out.iterdir()}
    for k in ('plan.demo.json','answers.demo.json'):
        files[k] = (HERE/k).read_bytes()
    files[SCORER] = (HERE.parents[2]/'scripts'/SCORER).read_bytes()
    files['verify.py'] = SELF_TEST.encode('ascii')
    doc = (HERE/'README.md').read_text(encoding='utf-8')
    usage = doc[doc.index('## 拿自己的日志测'):doc.index('## 对已公开真实选择做异构复核')]
    files['README.md'] = (f'''# RUA 双候选审计 / Choice only

解压后在本目录执行，Python 3.10+ 标准库，无需 GPU、模型、模拟器或 Git。只检查上层选择，不接受物理成功声明。

```sh
python -B -I -S verify.py
python -B -I -S {SCORER} plan.demo.json --pin {DEMO[0]} --answers answers.demo.json --seal {DEMO[1]} --text
```

第一条核对四份来自同一研究的真实选槽记录：X/Y 为正目标训练池，B 表示点名保护另一物体，U 表示不告诉其名字。64 个位置中只有 37 个观测到的决定，另 27 个为未知。不是四个独立模型的排名。第二条为人工示例（6 题、1 弃权、1 未知、双向正确 1/3）。将文件名与两个摘要改成自己的即可复用；去掉 `--text` 看完整 JSON，在命令末加 `--out new.json` 输出到新文件。`pins.json` 只对应本包中的四份实测账本。

''' + usage).encode('utf-8')
    buf = BytesIO()
    with ZipFile(buf,'w') as archive:
        for name,data in sorted(files.items()):
            need(Path(name).name==name and name.isascii(),'unexpected path')
            item = ZipInfo(name,date_time=(2027,1,2,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644<<16
            archive.writestr(item,data.replace(b'\r\n',b'\n'))
    return buf.getvalue()


def check(raw):
    # Only called on the archive constructed above, never on an input ZIP.
    with TemporaryDirectory() as tmp, ZipFile(BytesIO(raw)) as archive:
        need(archive.testzip() is None and len(archive.namelist())==14,'incomplete archive')
        archive.extractall(tmp)
        def run(*args):
            return subprocess.check_output([sys.executable,'-B','-I','-S',*args],cwd=tmp,timeout=30)
        need(b'4 decision ledgers verified' in run('verify.py'),'export verification failed')
        demo = json.loads(run(SCORER,'plan.demo.json','--pin',DEMO[0],'--answers','answers.demo.json','--seal',DEMO[1]))
        need(demo['requests']['correct_bounds']==[3,4] and demo['starts']['both_correct_bounds']==[1,1], 'wrong demo')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--expect')
    args = cli.parse_args()
    raw = payload()
    h = sha256(raw).hexdigest()
    if args.expect:
        need(h==args.expect,'changed portable kit')
    check(raw)
    if args.out:
        with args.out.open('xb') as out:
            out.write(raw)
    print('portable demo and 4 decision ledgers OK',len(raw),h)
