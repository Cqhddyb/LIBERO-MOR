"""Build a byte-stable uncompressed ZIP with the standalone verifier, never overwriting a file."""
import argparse
from io import BytesIO
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_atlas_native_kit as kit


def bundle(part):
    summary,files = kit.published(part)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer,'w') as z:
        for name in sorted(files):
            item = zipfile.ZipInfo(name, date_time=(1980,1,1,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item,files[name])
    data = buffer.getvalue()
    with zipfile.ZipFile(BytesIO(data)) as z:
        kit.need(z.testzip() is None and z.namelist()==sorted(files) and
                 all(z.read(k)==v for k,v in files.items()), 'archive mismatch')
    return summary,data


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--part',choices=('pilot','full'),default='full')
    p.add_argument('--out',type=Path,help='write once, otherwise print hashes only')
    args = p.parse_args()
    doc,raw = bundle(args.part)
    if args.out:
        with args.out.open('xb') as stream:
            stream.write(raw)
    print('index',doc['index_sha256'],'zip',kit.gate.digest(raw),'bytes',len(raw))
