"""Build the offline evaluator from an explicit allowlist. Never copy sensor bytes, a model or a workspace."""
import argparse
import bz2
from pathlib import Path
import sys
from zipfile import ZIP_STORED, ZipFile, ZipInfo

sys.path.insert(0,str(Path(__file__).resolve().parent))
import check277 as verify
from check277 import f, g, pin
from graph277 import HERE, ROOT


def files():
    fixture = f.validate(g.build())
    parts = {'graph.json.bz2':bz2.compress(f.encode(fixture)+b'\n')}
    checks = {}
    for label,reader in (('archived-2B-self',verify.native),('archived-8B-fixed',verify.fixed)):
        doc,expected = reader(fixture)
        parts[label+'.json'] = f.encode(doc)+b'\n'
        checks[label] = pin(expected)
        f.show(expected)
    parts['locks277.py'] = b'EXAMPLES = '+f.encode(checks)+b'\n'
    for path in [HERE/'flow277.py',HERE/'example_worker.py',HERE/'portable.md',
                 *(ROOT/'scripts'/('vla_diag_rua_'+suffix+'.py') for suffix in
                   ('completion','continuations','jsonl','handback_header'))]:
        parts[path.name] = path.read_bytes().replace(b'\r\n',b'\n')
    parts['SHA256SUMS'] = ''.join(f.digest(parts[k])+'  '+k+'\n' for k in sorted(parts)).encode()
    return parts


def bundle(out):
    parts = files()
    with ZipFile(out,'x',compression=ZIP_STORED) as z:
        for k,v in sorted(parts.items()):
            info = ZipInfo(k,(1980,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,v)
    with ZipFile(out) as z:
        f.need(z.namelist()==sorted(parts) and all(z.read(k)==v for k,v in parts.items()),'invalid package')
    print('files',len(parts),'bytes',out.stat().st_size,'sha256',f.digest(out.read_bytes()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    bundle(parser.parse_args().output)
