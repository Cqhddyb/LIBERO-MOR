"""Rebuild the 10-policy physical opportunity report without calling a policy or simulator."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
RELEASE = SHARED/'codex-079-multimodel-ten-policy-canonical-release/release'
sys.path[:0] = [str(HERE), str(SHARED/'codex-081-full-process-core-paired-matrix')]
import evidence503 as evidence
from evidence503 import src, a, history, need, pin, decode, rc
import paired_matrix
import vla_diag_recovery_report as report

PROJECTION = '61fadcbc1f3a01c20e7199defb1c57a227593522f6f89065c824c0751e8eb0d8'
REFERENCE = HERE/'report.json'


def inputs():
    eps, ledger, firsts = src.sources()
    need(eps == rc.overlap.manifest() and a.verify(history.ARCHIVE)['core_n'] == 5255, 'core audit')
    need(a.sha(RELEASE/'ledger.json') == history.LEDGER and a.read(RELEASE/'ledger.json')['models'] == ledger,
         'release audit')
    clean = {e['pair_group_id']: e['episode_id'] for e in eps if e['probe'] == rc.CLEAN}
    for ep, row in zip(eps, paired_matrix.build_matrix()['rows'], strict=True):
        need(row['episode_id'] == ep['episode_id'] and clean[ep['pair_group_id']] == row['paired_clean_id'],
             'pairing drift')
    plan = rc.schedule(eps)
    doc = decode((HERE/'physical.json').read_bytes())
    need(pin(doc) == PROJECTION and doc['models'].keys() == ledger.keys(), 'supplement drift')
    need({k: v for k, v in doc.items() if k not in ('models', 'common_start')} == evidence.header(plan),
         'supplement schema')
    return eps, ledger, firsts, plan, doc


def build():
    eps, ledger, firsts, plan, doc = inputs()
    starts = dict(zip(plan, doc['common_start'], strict=True))
    loc = {e['episode_id']: i for i, e in enumerate(eps)}
    cards, panels = {}, {}
    for mid in history.MODELS:
        record = ledger[mid]
        card = history.card_for(mid, record)
        need(a.read(RELEASE/f'diagnostic_card_{mid}.json') == card, 'release card')
        cards[mid] = card['card_sha256']
        panel = panels[mid] = {}
        for (g, specs), side in zip(plan.items(), doc['models'][mid], strict=True):
            outputs = []
            for spec in specs:
                i = loc[spec['episode_id']]
                outputs.append(history.unpack(firsts[mid]['rows'][i], spec, record['core'][i]))
            events = [o[0] for o in outputs]
            panel[g] = report.trial(specs, events, outputs[2][1]['probe_events'], side)
    return dict(report.report(plan, cards, panels, starts), manifest=a.MANIFEST_HASH, ledger=history.LEDGER,
                events=history.PROJECTION_SHA, supplement=PROJECTION)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new', type=Path, help='write a new report, refuse to overwrite')
    args = cli.parse_args()
    result = build()
    if args.new:
        with args.new.open('xb') as f:
            f.write(json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n')
    else:
        need(pin(result) == pin(decode(REFERENCE.read_bytes())), 'report has changed')
    print(report.text(result))
    print('Canonical SHA-256:', pin(result))
