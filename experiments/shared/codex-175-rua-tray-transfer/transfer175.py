"""Open only the eight remaining sensor packets after checking the bound development controls."""
import argparse
from pathlib import Path

import motion175 as motion
import routes175 as routes
import skill175 as optics
from gate175 import HERE, need, read

DEV_CONTROLS = 'c384aad6196bd80193d348e28588bf7dc98d671136f7e44c182cb287b3af4cb9'


def verify_dev():
    dev = motion.development()
    metrics = motion.verify_panel(dev,read(HERE/'dev_controls.json',DEV_CONTROLS))
    need(len(metrics)==8 and all(m is not None for m in metrics),'incomplete development controls')
    jobs = [j for j in routes.locked()['rows'] if j['split']=='transfer']
    old = {d['key'] for d in dev}
    need(len(jobs)==32 and old.isdisjoint(j[k] for j in jobs for k in ('primary','added')),'reissued key')
    return metrics


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--run',type=Path,required=True)
    a = parser.parse_args()
    verify_dev()
    source = a.source.resolve(strict=True)
    root = a.run.resolve()
    root.mkdir()
    optics.run(root/'primary',source,'transfer')
    primary = read(root/'primary/detections.json')
    routes.additional(root/'extra',source,root/'primary','transfer',primary)
