"""Post hoc process check: separate destination misses from unmonitored pathways to collateral motion."""
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import independent267 as evidence


def analyze():
    report = evidence.verify(True)
    jobs = evidence.load(HERE/'plan.json.gz',evidence.ROSTER)['jobs']
    rows = evidence.load(HERE/'pilot.json')+evidence.load(HERE/'rest.json.gz')
    evidence.require(evidence.digest(rows)==report['receipts'])
    outcomes,misses = Counter(),Counter()
    changed = []
    for i,(job,row) in enumerate(zip(jobs,rows,strict=True)):
        flags = evidence.count(i,job,row)
        outcomes[str(int(flags['strict']))+str(int(flags['tolerant']))] += 1
        stream = row['physical']['streams']
        if not flags['witnessed']:
            missing = [k[0] for k in job['goal'].split('-') if not stream['atoms'][k].endswith('3'*10)]
            misses[''.join(missing) or 'other'] += 1
        side = stream['collateral']
        body = side['by_body']['white_yellow_mug_1']
        if not body['within_limits']:
            changed.append(dict(index=i,slot=job['slot'],strict=flags['strict'],tolerant=flags['tolerant'],
                                max_mm=body['max_mm'],max_deg=body['max_deg'],
                                direct_robot_ticks=side['contact_ticks'],other_run3=flags['other_run3']))
    return dict(receipts=report['receipts'],strict_tolerant=dict(outcomes),
                missing_supported_goal_on_unwitnessed=dict(misses),bystander_beyond_limits=changed)


if __name__=='__main__':
    print(json.dumps(analyze(),sort_keys=True))
