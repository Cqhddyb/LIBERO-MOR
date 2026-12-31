"""Build or byte-verify a deterministic trusted-host ZIP. Never execute the supplied ZIP."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-395-rua-menu-crossover'
KIT = HERE.parent/'codex-390-atlas-order-kit'
sys.path[:0] = [str(PREV),str(KIT)]
import menu395 as m
from menu395 import pin,enc,sha,read,save,need,src
import bundle390 as kit

PARENT = 'acb45be5305e25f0b09d24ea61f3a4e9bdda6a06841a0647a9cca7610b177737'


def sources():
    data = m.verify()
    need(pin(data)==PARENT,'crossover drift')
    old = [r for p in src.PHASES for r in src.verify(p)['records']]
    original = [r for p in src.PHASES for r in src.roster(p)]
    cases,example = [],[]
    for b,roster,history in [(False,original,old),(True,m.roster(),data['records'])]:
        for c,r in zip(roster,history,strict=True):
            t = r['turn']
            need(t['header']==c['header'] and r['key']==c['key'],'unpaired reply')
            cases.append(dict(index=c['index'],first=c['first'],reverse=b,request=c['request'],images=c['images'],
                              header=c['header'],packet=t['packet']))
            example.append({k:t[k] for k in ('header','packet','value','wait_ns')})
    panel = dict(version='paired-menu-host-v1',inputs=[m.BASE,PARENT],archived_actor=pin(['published',m.BASE,PARENT]),
                 cases=cases,example=pin(example))
    return panel,example,data['summary']


def payload():
    panel,example,expected = sources()
    docs,stats = kit.audit.collect()
    raw,anchor,_,_ = kit.assemble(docs,stats)
    need(sha(raw)==read(KIT/'archive.json')['archive_sha256'],'source order kit drift')
    with ZipFile(BytesIO(raw)) as z:
        files = {name:z.read(name) for name in z.namelist() if name!='README.md'}
    need(sha(files['catalog.json'])==anchor,'catalog drift')
    files['panel.json'] = enc(panel)+b'\n'
    files['example-menu.json'] = enc(example)+b'\n'
    for path in (HERE/'menu.py',HERE/'portable.md',Path(m.sdk.__file__),Path(src.sdk.__file__),Path(m.wire.__file__)):
        need(path.resolve(strict=True)==path,'indirect source')
        files['README.md' if path.name=='portable.md' else path.name] = path.read_bytes().replace(b'\r\n',b'\n')
    out = BytesIO()
    with ZipFile(out,'w') as z:
        for name,content in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system,info.external_attr = 3,0o100644<<16
            z.writestr(info,content)
    return out.getvalue(),pin(panel),expected


def check(raw,anchor,expected):
    import json
    with TemporaryDirectory() as tmp, ZipFile(BytesIO(raw)) as z:
        need(len(z.namelist())==14 and z.testzip() is None and all(Path(n).name==n for n in z.namelist()),'bad ZIP')
        z.extractall(tmp)
        def run(*args):
            p = subprocess.run([sys.executable,'-B','-I','-S',*args],cwd=tmp,capture_output=True,timeout=40)
            need(p.returncode==0,p.stderr[-800:])
            return json.loads(p.stdout)
        result = run('menu.py','--pin',anchor,'--html','card.html','example')
        page = (Path(tmp)/'card.html').read_text(encoding='utf8')
        need(pin(result) in page and page.count('<tr>')==73 and '<script' not in page and
             page==(HERE/'report.html').read_text(encoding='utf8'), 'wrong rendered record set')
        need(enc(result['card'])==enc(expected['card']) and enc(result['decisions'])==enc(expected['rows']) and
             result['wait_ns']['reverse']=={k:v for k,v in expected['clocks']['wait_ns'].items() if k!='max_ns'} and
             not result['certified'] and not result['physical_rollouts'],'sample disagreement')
        need(run('order.py','--pin',read(KIT/'archive.json')['catalog_sha256'],'list')['requests']==64,'wrong roster')
        smoke = run(str(HERE/'smoke396.py'),anchor)
        return dict(example=pin(result),smoke=smoke,files=len(z.namelist()))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--build',type=Path)
    mode.add_argument('--verify',type=Path)
    opt = cli.parse_args()
    raw,anchor,expected = payload()
    info = dict(archive_sha256=sha(raw),bytes=len(raw),panel=anchor,**check(raw,anchor,expected))
    if opt.build:
        need(not opt.build.exists(),'output exists')
        if (HERE/'archive.json').exists():
            need(enc(read(HERE/'archive.json'))==enc(info),'archived package drift')
        with opt.build.open('xb') as stream:
            stream.write(raw)
        if not (HERE/'archive.json').exists():
            save(HERE/'archive.json',info)
    else:
        need(enc(read(HERE/'archive.json'))==enc(info) and opt.verify.read_bytes()==raw,'package mismatch')
    print(info)
