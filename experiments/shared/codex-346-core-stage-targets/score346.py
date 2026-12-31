"""Restore the complete pinned 09b panel, then score the pre-enrolled requests."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit346 as audit
from audit346 import x, need, digest, compare
import motion_projection as motion
import vla_diag_core_transfer as transfer

ELIGIBLE = '5fbd0224298a7b8e0493669415e9b08635055725af1b3ef533a5127ea0a9ca54'


def panels():
    proofs,qual = audit.build()
    need(digest(qual)==ELIGIBLE,'qualification changed')
    compare('eligibility.json',qual)
    for arm,doc in proofs.items():
        compare(arm+'.json',doc)
    archive = audit.archive()
    checks = motion.changes_report(archive)
    runs = {}
    for arm in audit.panel.ARMS:
        report,rows = motion.unpack(archive['policies'][arm],arm)
        need(report==checks[arm] and len(rows)==560,'incomplete archive')
        runs[arm] = report['card'],rows
    return proofs,qual,runs


def build():
    proofs,qual,runs = panels()
    results = {}
    before = None
    for arm in audit.UPDATES:
        status = qual['arms'][arm]
        report = transfer.score(proofs[arm],status['screen']['evidence'],runs[arm],runs['zero'])
        need(report['counts']=={x.MIXED:40,x.NEITHER:10},'changed strata')
        ref = report.pop('reference')
        report['from_zero'] = ref.pop('to_update')
        need(before is None or before==ref,'different reference or target orientation')
        before = ref
        results[arm] = dict(fit_passed=status['fit_passed'],**report)
    return dict(eligibility=ELIGIBLE,archive=audit.PROJECTION,zero=before,updates=results,
                inference_calls=0,new_rollouts=0,stage_only=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--publish',action='store_true')
    result = build()
    compare('transfer.json',result,ap.parse_args().publish)
    print(digest(result))
    for name,grp in [('zero',result['zero']['same_requests']),*((k,r['results']) for k,r in result['updates'].items())]:
        for level,row in grp.items():
            print(name,level,row['pairs'],row['all_four'])
