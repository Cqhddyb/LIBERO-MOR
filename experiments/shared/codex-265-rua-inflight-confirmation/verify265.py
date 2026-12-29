"""Verify the extracted, offline confirmation kit. No model or simulator."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--synthetic',action='store_true')
    args = ap.parse_args()
    root = Path(__file__).resolve().parent
    files = json.loads((root/'checksums.json').read_bytes())
    for name,pin in files.items():
        f = root/name
        if not f.resolve().is_relative_to(root) or sha256(f.read_bytes()).hexdigest()!=pin:
            raise ValueError('changed kit')
    sys.path.insert(0,str(root))
    import card265
    result = dict(archived=card265.verify(),synthetic=None,external_host=None)
    if args.synthetic:
        from scripts.vla_diag_rua_inflight import self_check
        result['synthetic'] = self_check()
        if result['synthetic']['digest']!='ea461a35394313cf4084bd5d284c13f35399df28f6916160bd40a069590119fa':
            raise ValueError('unexpected synthetic result')
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
