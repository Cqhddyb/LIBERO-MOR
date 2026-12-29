"""Recount 279 and 280, without running a controller, simulator or renderer."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if (HERE/'experiments').is_dir():
    HERE /= 'experiments/shared/codex-280-rua-one-second-grace'
sys.path.insert(0,str(HERE))
import card280
import card279


def verify():
    early = card279.verify()
    delay = card280.verify()
    for source,data in delay['by_source'].items():
        ref = early['by_source'][source]['arms']['command']
        for sub,old in [('all','all'),('changed','early')]:
            for k,name in [('continue','before'),('immediate','after')]:
                a,b = data[sub]['arms'][k],ref[old][name]
                card280.need(data[sub]['n']==b['n'] and a['held20']==b['strict20'] and
                             a['low_impact']==b['tolerant'] and all(a[v]==b[v] for v in
                             ('strict','ever','lost','other_run3','late')),'original arm changed')
    card279.display(early)
    card280.display(delay)
    print('Verified cards:',card280.digest(early),card280.digest(delay))


if __name__=='__main__':
    verify()
