"""Package only the public projections and their standard-library readers."""
from hashlib import sha256
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
FILES = ('RUN.md','crossed334.py','audit334.py','test_crossed334.py',
         *(track+'-'+suffix for track in ('native','rua') for suffix in
           ('plan.json.gz','events.json.gz','card.json')))


def build(dest):
    with zipfile.ZipFile(dest,'x') as z:
        for name in FILES:
            data = (HERE/name).read_bytes()
            if not name.endswith('.gz'):
                data = data.replace(b'\r\n',b'\n')
            info = zipfile.ZipInfo(name,(2026,12,31,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info,data)
    print(len(FILES),dest.stat().st_size,sha256(dest.read_bytes()).hexdigest())


if __name__=='__main__':
    build(Path(sys.argv[1]))
