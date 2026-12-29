"""Package all and only four-way geometry witnesses after the full parent is sealed."""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from controls272 import audit, demo, digest, encoded, need, proof, read
import card270 as parent

PARENT = '1a7f56a702f1994aaba843c6efbba6ea4cc0d77b5597707a8521a6e94fcb6f75'
TOOL = 'vla_diag_destination_square_audit.py'


def cross(card):
    """Do not invent front/wrist hashes for the historical headless controls."""
    jobs,rows,old,prior = proof.inputs(True)
    groups = {}
    for job,row in zip(jobs+old,rows+prior,strict=True):
        logs = row['physical']['streams']
        _,_,a,b = job['scene'].split('--')
        names = [k+'_1' for k in (a,b,'wooden_tray','basket','white_yellow_mug')]
        masks = {k:logs['fingers'][n] for k,n in zip(audit.FINGERS,names,strict=True)}
        outcome = audit.endpoint(job['goal'],logs['atoms'],masks)
        group = groups.setdefault(job['slot'],{})
        need(job['goal'] not in group,'reused cell')
        group[job['goal']] = outcome
    need(len(groups)==175 and all(set(x)==set(audit.GOALS) for x in groups.values()),'incomplete controls')
    changes = {}
    for i,axis in enumerate('AB'):
        counts = Counter()
        for group in groups.values():
            counts.update(audit.compare(group,i))
        expected = card['core']['edges'][axis]
        need(counts['edges']==350 and counts['follows']==expected['changed'] and
             counts['fixed_correct']==expected['fixed'] and counts['strict_both']==expected['strict'],
             'single-target registration drift')
        changes[axis] = dict(counts)
    strict = sum(group[g][0] for group in groups.values() for g in audit.GOALS)
    chosen = card['core']['square_slots']
    need(all(all(flag and None not in local for flag,local in groups[slot].values()) for slot in chosen),
         'bad release subset')
    return dict(schema='square-geometry-crosscheck-v1',parent=PARENT,starts=len(groups),existing_controls=700,
                strict=strict,axes=changes,export_starts=len(chosen),export_requests=4*len(chosen),
                camera_admitted=None,model_calls=0,policy_score=None)


def build():
    need(PARENT is not None,'full source not yet sealed')
    card = parent.build(True)
    need(digest(card)==PARENT==digest(read(parent.HERE/'card.json')),'wrong parent')
    synthetic = demo()
    need(digest(synthetic)==digest(read(HERE/'synthetic.json')),'different fixtures')
    controls = cross(card)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)/'kit'
        pin = parent.export(card,folder)
        doc = audit.verify(folder,pin)
        need(len(doc['entries'])==controls['export_requests'],'export omitted a request')
        inputs = {'README.md':(HERE/'portable.md').read_bytes(),TOOL:(HERE.parents[2]/'scripts'/TOOL).read_bytes(),
                  'synthetic.json':encoded(synthetic)+b'\n','controls.json':encoded(controls)+b'\n'}
        for file in folder.rglob('*'):
            if file.is_file():
                inputs[file.relative_to(temp).as_posix()] = file.read_bytes()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            for name,raw in sorted(inputs.items()):
                entry = zipfile.ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                z.writestr(entry,raw.replace(b'\r\n',b'\n'))
    archive = buf.getvalue()
    return dict(manifest=pin,controls=controls,sha256=sha256(archive).hexdigest(),size=len(archive),files=len(inputs)),archive


def external(doc,archive):
    with tempfile.TemporaryDirectory() as temp,zipfile.ZipFile(io.BytesIO(archive)) as z:
        need(z.testzip() is None and len(set(z.namelist()))==doc['files']==len(z.namelist()),'bad ZIP')
        z.extractall(temp)
        cmd = [sys.executable,'-B','-I','-S',TOOL,'kit','--pin',doc['manifest']]
        ok = subprocess.run(cmd,cwd=temp,capture_output=True,timeout=60)
        need(ok.returncode==0 and str(doc['controls']['export_requests']) in ok.stdout.decode(),'external verify')
        file = next((Path(temp)/'kit').glob('*/*/episode.bddl'))
        file.write_bytes(file.read_bytes()+b' ')
        bad = subprocess.run(cmd,cwd=temp,capture_output=True,timeout=60)
        need(bad.returncode!=0 and not bad.stdout,'altered file accepted')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path)
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    doc,data = build()
    external(doc,data)
    if args.write:
        with (HERE/'archive.json').open('xb') as out:
            out.write(encoded(doc)+b'\n')
    need(digest(doc)==digest(read(HERE/'archive.json')),'different release bytes')
    if args.out:
        with args.out.open('xb') as out:
            out.write(data)
    print(json.dumps(doc,sort_keys=True))
