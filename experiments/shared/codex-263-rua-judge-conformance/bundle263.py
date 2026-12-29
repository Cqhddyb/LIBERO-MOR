"""Create a deterministic offline judge preflight kit with no precomputed verdicts."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card263 as card


def bundle():
    summary,batches = card.build()
    card.require(summary==card.load(card.HERE/'card.json'),'changed inputs')
    files = {k+'.json':card.encode(v)+b'\n' for k,v in batches.items()}
    for name,path in [('README.md',card.HERE/'portable.md'),('example_judge.py',card.HERE/'example_judge.py'),
                      ('check_endpoint.py',Path(card.checker.__file__))]:
        files[name] = path.read_bytes().replace(b'\r\n',b'\n')
    for key,row in summary['panels'].items():
        card.require((key+'.json').encode() in files['README.md'] and row['challenge'].encode() in files['README.md'],
                     'stale instructions')
    data = BytesIO()
    with ZipFile(data,'w') as z:
        for name,content in sorted(files.items()):
            entry = ZipInfo(name,(1980,1,1,0,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry,content)
    with ZipFile(data,'r') as z:
        card.require(z.testzip() is None and len(z.namelist())==8 and
                     {k:z.read(k) for k in z.namelist()}==files,'archive mismatch')
    return data.getvalue()


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('bundle263.py NEW_FILE.zip')
    blob = bundle()
    with Path(sys.argv[1]).open('xb') as out:
        out.write(blob)
    print(sha256(blob).hexdigest(),len(blob))
