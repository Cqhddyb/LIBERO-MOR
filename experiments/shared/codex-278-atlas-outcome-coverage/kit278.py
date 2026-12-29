"""Build the portable offline outcome audit. Uses only public projections."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
SCORER = 'vla_diag_atlas_outcomes.py'
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import audit278 as audit
import vla_diag_atlas_outcomes as grade


def build(out):
    audit.verify()
    plan,log,card = [grade.read(HERE/n) for n in audit.LOCKS]
    stamp = audit.LOCKS['plan.json.gz']
    grade.require(grade.score(plan,stamp,log)==card,'mismatched scorer')
    cmd = ('Atlas Outcomes 278: Python 3.10+, standard library. No inference or authentication.\n'
           'Run once from the extracted folder; choose a fresh filename for --goals.\n\n'
           'python -B -I -S audit278.py\n'
           f'python -B -I -S {SCORER} plan.json.gz events.json.gz --pin {stamp} --check card.json --goals goals.json\n\n'
           'For a new independently verified set use your own plan, observations, trusted pin and --out.\n'
           'See README.md. The relative source links there refer to the original repository.\n')
    files = {'RUN.txt':cmd.encode()}
    for f in [HERE/n for n in (*audit.LOCKS,'audit278.py','README.md')]+[HERE.parents[2]/'scripts'/SCORER]:
        raw = f.read_bytes()
        files[f.name] = raw if f.suffix=='.gz' else raw.replace(b'\r\n',b'\n')
    with ZipFile(out,'x') as dest:
        for name,raw in sorted(files.items()):
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644<<16
            dest.writestr(item,raw)
    with ZipFile(out) as z:
        grade.require(z.namelist()==sorted(files) and all(z.read(n)==v for n,v in files.items()),'bad release')
    print('files',len(files),'bytes',out.stat().st_size,'SHA256',sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('kit278.py NEW_PATH.zip')
    build(Path(sys.argv[1]))
