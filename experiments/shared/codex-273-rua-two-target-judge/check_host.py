"""One-command check of the host callback on the two published challenge arrays."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import example_host
import vla_diag_rua_pair_judge as judge

PINS = {'boundaries':'84ab60d2837f1a80bea6b6d2ea177b576b7815c8d91dcefcdd6a0b498f522a65',
        'controls':'b9ca1c4bde326e205732ae8abbe85882ff6d14c0a084743e25d064afcec1ba66'}


def check():
    ok = True
    for key,expected in PINS.items():
        batch = judge.read(HERE/(key+'.json'))
        judge.need(judge.pin(batch)==expected,'input changed')
        result = judge.compare(batch,expected,example_host.reply(batch))
        print(judge.encode(dict(panel=key,**result)).decode())
        ok = ok and result['ok']
    return ok


if __name__=='__main__':
    if not check():
        raise SystemExit(2)
