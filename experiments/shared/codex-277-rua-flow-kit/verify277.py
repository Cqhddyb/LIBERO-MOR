"""No worker start. Compare saved IPC receipts with the public graph and all three upstream scorers."""
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import check277 as verify
from check277 import g, f, pin, need

RECEIPT = 'e1c6754d1fad6dffb5f4192b95ce2845dff20258a09ea369ab0c825af11dd86e'
PACKAGE = 'ce40b7459e8a22520ac13dc0a97d2122b3b8666ea551ccc213e6e6642f07140c'


def checked():
    raw = gzip.decompress((g.HERE/'template-receipts.json.gz').read_bytes())
    data = json.loads(raw,object_pairs_hook=f.strict_object)
    need(f.encode(data)+b'\n'==raw and pin(data)==RECEIPT and data['contract']==f.FIXTURE and
         data['template'] is True and data['package']==PACKAGE,'changed integration ledger')
    need(f.digest((g.HERE/'example_worker.py').read_bytes().replace(b'\r\n',b'\n'))==data['worker'],'changed control')
    graph = g.build()
    doc,result = verify.demo(graph)
    need(doc==data['answers'] and data['summary']==pin(result) and
         len(data['waits'])==len(doc['answers'])==result['distinct']==480 and
         all(type(t) is int and t>0 for t in data['waits']),'different controller or missing round trip')
    _,base = verify.native(graph)
    _,fixed = verify.fixed(graph)
    need((base['distinct'],fixed['distinct'],fixed['shared_across_panels'])==(110,374,80),'different examples')
    return result


if __name__=='__main__':
    print('Template connectivity control, not a learned policy:')
    f.show(checked())
