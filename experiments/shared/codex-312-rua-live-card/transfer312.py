"""Recreate a public example card from the complete named controller submission."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-309-rua-named-skills'),str(HERE.parents[2]/'scripts')]
import read309 as worker
import vla_diag_rua_live_card as cli
from vla_diag_rua_live_card import need, pin

SOURCE = '2c5a2a53ca1e235e9b86a0bd75c25600c1901606bbe4ff227045853cca4a936e'
RESULT = '2eeb0ec9a31ad9c0ac70d0fa049b2a93639e946729a1c68ca548b15becd40f6d'
PLAN = 'd3f655215ee4a527113090b201e870747199fb180c3cc5a45dd2c54c2cf80701'


def example():
    archive = worker.read('transfer.json.gz')
    need(pin(archive)==SOURCE,'wrong archive')
    original = worker.report('transfer',archive)
    need(pin(original)==RESULT,'changed worker evidence')
    # Only inputs available to any external participant. Do not require local model timings.
    card = cli.card(archive['submission'],PLAN)
    host = original['results']
    expected = dict(host,timing=dict(host['timing'],worker_per_call=None))
    need(pin(expected)==card['verified_host_report'] and original['handbacks']==card['control'] and
         card['timing']['model_compute'] is None,'misattributed worker time or altered receipts')
    return card


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'expected write or verify')
    file = HERE/'participant.json'
    result = example()
    if sys.argv[1]=='write':
        with file.open('x',encoding='utf8',newline='\n') as stream:
            stream.write(json.dumps(result,sort_keys=True,allow_nan=False,indent=2)+'\n')
    need(pin(json.loads(file.read_bytes(),object_pairs_hook=cli.fresh.wire.strict_object))==pin(result),
         'different diagnostic card')
    print(pin(result))
    print(cli.render(result))
