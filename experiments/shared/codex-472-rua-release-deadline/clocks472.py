"""Read the completed 443 decisions. This file never opens any later physics result."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import deadline472 as d
import vla_diag_rua_reply_margin as timing


def audit():
    cells = d.originals()
    report = {}
    for h in (150,210):
        rows = [r for r,*_ in cells if r['end']==h]
        summary = timing.summarize(rows,280,h)
        d.need(summary['episodes']==16, 'wrong reference')
        for k,record in summary['first_miss'].items():
            # Cumulative checks against the original nanosecond stamps, independently of tick rounding.
            prior = 0
            for layer,timer in zip(timing.LAYERS,timing.TIMERS,strict=True):
                missing = sum(x[timer]+int(k)*50_000_000>(280-h)*50_000_000 for x in rows)
                d.need(record[layer]==missing-prior, 'double-counted wait')
                prior = missing
            d.need(record['fits']==16-prior, 'remaining responses')
        report[str(h)] = summary
    return dict(reference=d.prior.REPORT,clocks=report,model_calls=0,rollouts=0)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--save',action='store_true')
    args = cli.parse_args()
    out = audit()
    path = d.HERE/'clocks.json'
    if args.save:
        d.save(path,out)
    d.need(d.canonical(out)==d.canonical(d.read(path)), 'changed clocks')
    print(d.digest(out))
