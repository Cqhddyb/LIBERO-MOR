"""Build a deterministic offline-only projection and test the CLI in a new clean directory."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SUP = HERE.parent/'codex-407-rua-retry-supervisor'
sys.path[:0] = [str(HERE),str(SUP)]
import takeover as host
from takeover import need, pin, enc, read, sha, save, q


def material(archive):
    import supervisor407 as src
    spec,physical,jobs = src.locked(archive)
    need(pin(spec)=='d2b56bc4cfa90fee7a000010c21ac5078a315249904155d4e385b7342cf31a32','different inputs')
    release = read(SUP/'release.json')
    need(release==src.authorize(spec,release['issuer']),'invalid supervisor release')
    ledger,result = src.measured(spec,physical,jobs,read(SUP/'turns.json'))
    need(enc(ledger)==enc(read(SUP/'ledger.json')) and enc(result)==enc(read(SUP/'summary.json')),
         'changed raw choice projections')
    rows = []
    for r in physical['rows']:
        text = src.h.pairs.reference.generate(int(r['pair'].split('-')[1]),r['side'])[0]['instruction']
        rows.append(dict(r,instruction=text))
    panel = dict(version=q.VERSION,plan=pin(spec),rows=rows,packets=[t['packet'] for t in spec['registration']],
                 archived=ledger['actor'],example=pin(ledger),answers=host.receipts(ledger))
    for j,(key,(d,v,m,header)) in zip(jobs,host.cases(panel,pin(panel)),strict=True):
        need((j['decision'],j['view'],j['mapping'],j['header'])==(d,v,m,sha(header)), 'presentation drift')
    report = host.score(panel,pin(panel),ledger,ledger['actor'],pin(ledger))
    need(enc(report['card'])==enc(result['card']) and report['wait']==result['wait'], 'scoring disagreement')
    return panel,ledger,report


def build(panel,ledger,report):
    table = {f.name:f.read_bytes().replace(b'\r\n',b'\n') for f in
             (HERE/'takeover.py',HERE/'test409.py',Path(q.__file__))}
    table['README.md'] = (HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')
    table['panel.json'] = enc(panel)+b'\n'
    table['example.json'] = enc(ledger)+b'\n'
    table['report.html'] = host.html(report).encode('utf8')
    data = BytesIO()
    with ZipFile(data,'w') as z:
        for k,b in sorted(table.items()):
            info = ZipInfo(k)
            info.create_system,info.external_attr = 3,0o100644<<16
            z.writestr(info,b)
    blob = data.getvalue()
    meta = dict(archive=sha(blob),bytes=len(blob),files=len(table),panel=pin(panel),example=pin(ledger),
                report=pin(report),html=sha(table['report.html']))
    return blob,meta


def smoke(blob,meta):
    # Only extract a freshly compiled local payload. No code from --verify input is opened.
    with TemporaryDirectory() as temp:
        root = Path(temp)
        with ZipFile(BytesIO(blob)) as z:
            need(z.testzip() is None and len(z.namelist())==7 and all(Path(k).name==k for k in z.namelist()),
                 'unexpected package path')
            z.extractall(root)
        def invoke(*args,ok=True):
            p = subprocess.run([sys.executable,'-B','-I','-S','takeover.py','--pin',meta['panel'],*args],
                               cwd=root,capture_output=True,timeout=30)
            need((p.returncode==0)==ok,'CLI failed or accepted a negative control')
            if ok:
                return host.json.loads(p.stdout)
        subprocess.run([sys.executable,'-B','-I','-S','test409.py'],cwd=root,timeout=30,check=True)
        result = invoke('--html','render.html','example')
        need(pin(result)==meta['report'] and (root/'render.html').read_bytes()==(root/'report.html').read_bytes(),
             'HTML or JSON difference in isolated reader')
        actor = pin(['negative-control',meta['panel']])
        reservation = invoke('register',actor)
        doc = read(root/'example.json')
        doc.update(actor=actor)
        doc['records'].reverse()
        save(root/'copied.json',doc)
        args = ['--actor',actor,'--commitment',reservation['commitment']]
        invoke('score','copied.json',*args,'--seal',pin(doc),ok=False)
        # Synthetic external response: fixed code, distinct artificial times, never report as inference.
        for i,r in enumerate(doc['records']):
            r.update(value=True,wait_ns=10+i)
        save(root/'fixture.json',doc)
        check = invoke('score','fixture.json',*args,'--seal',pin(doc))
        need(reservation['calls']==len(doc['records']) and all(r['fixed_true']==len(doc['records'])//4
             for r in check['card']['views'].values()),'synthetic submission scored incorrectly')


def fake():
    import test409
    panel,_ = test409.fixture()
    ledger = dict(actor=panel['archived'],panel=panel['plan'],records=[
        dict(packet=p,value=False,wait_ns=1000+i) for i,p in enumerate(panel['packets'])])
    panel.update(example=pin(ledger),answers=host.receipts(ledger))
    return panel,ledger,host.score(panel,pin(panel),ledger,panel['archived'],pin(ledger))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--archive',type=Path,help='verified 402 ZIP')
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--synthetic',action='store_true')
    mode.add_argument('--build',type=Path)
    mode.add_argument('--verify',type=Path)
    a = cli.parse_args()
    data = fake() if a.synthetic else material(a.archive)
    blob,meta = build(*data)
    smoke(blob,meta)
    if not a.synthetic:
        if (HERE/'archive.json').exists():
            need(read(HERE/'archive.json')==meta,'publication drift')
        if a.build:
            with a.build.open('xb') as out:
                out.write(blob)
        else:
            need(a.verify.read_bytes()==blob,'archive drift')
    print(enc(meta).decode())
