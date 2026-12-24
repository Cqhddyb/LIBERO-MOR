"""09b recovery of a specific failure *before* creating the third smoke directory.

Never resume a partial Core or choose which condition to repeat. Use the original node,
devices and software. Only two previously completed smoke bundles are admissible.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import time

import changes_panel as panel
from factor_integrity import digest_file, require

CHECK = {
    'zero': '5c267def317cd7b14040c685c1586ca7449d85c475052ec1174be067e33cefdb',
    'A0D0': '50332f195d70d6770060e98fb1198de585deba8713476b95b87485aa6da8d22b',
    'A0D1': '150357f712242f9248f7be8101d34205dbc023fa8fdafa1fd16a7dba336b2623',
}
CARDS = {
    'zero': '2935e3275c8402a2f8d92035c5143c1891104391ecd1d1ee00acc3a5e02a4e62',
    'A0D1': 'b66604266356668a100b86eef24332c980f3e0d03772fe8339244290ca892a47',
}


def restore(old, new):
    require(not (old/'core').exists() and not (old/'core').is_symlink() and
            {p.name for p in (old/'smoke').iterdir()} == set(CARDS), 'Unexpected prior work')
    new.mkdir(parents=True, exist_ok=False)
    for arm, digest in CHECK.items():
        src = old/f'check-{arm}.log'
        require(digest_file(src)==digest, 'Unrecognized check')
        dest = new/src.name
        shutil.copyfile(src, dest)
        require(digest_file(dest)==digest, 'Changed check')
        doc = json.loads(dest.read_bytes())
        require(doc['adapter']==panel.identity(arm) and doc['applicable']==560 and
                doc['physical_runs']==0 and doc['nc']=={}, 'Wrong preflight')
    for arm, digest in CARDS.items():
        root = new/'smoke'/arm
        root.mkdir(parents=True)
        for file in ('episodes.jsonl','run.json','replay.json','card.json'):
            source = old/'smoke'/arm/file
            require(not source.is_symlink() and source.is_file(), 'Missing file')
            shutil.copyfile(source,root/file)
        require(digest_file(root/'card.json')==digest, 'Unrecognized smoke')
        panel.verify_bundle(root,arm,'smoke')
    print('RESTORED 3 checks and 2 smoke bundles',flush=True)


def run(args):
    require(args.gpus==[4,5,6], 'Use original mapping')
    panel.preflight(args.inputs,args.gpus)
    restore(args.previous,args.out)
    panel.run_one(args,'A0D0',args.gpus[1],'smoke')
    ids = panel.audit_panel(args.out/'smoke','smoke')
    panel.v.save(args.out/'smoke-receipts.json',ids)
    print('ACCEPTED smoke',flush=True)
    time.sleep(15)
    print('START core',flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = []
        for arm,gpu in zip(panel.ARMS,args.gpus,strict=True):
            if tasks:
                time.sleep(30)  # stagger independent EGL enumerations; each run still gates its device
                for job in tasks:
                    if job.done():
                        job.result()
            print('START core',arm,flush=True)
            tasks.append(pool.submit(panel.run_one,args,arm,gpu,'core'))
        for job in tasks:
            job.result()
    ids = panel.audit_panel(args.out/'core','core')
    panel.v.save(args.out/'core-receipts.json',ids)
    for before,after in panel.PAIRS:
        diff = panel.compare_runs(args.out/'core'/before,args.out/'core'/after)
        require(diff['common']==560,'Incomplete common support')
        panel.v.save(args.out/(before+'-to-'+after+'.json'),diff)
    print('COMPLETE 3x560, 3x2 smoke separate',flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('inputs','previous','out'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--worker-python',required=True)
    parser.add_argument('--gpus',type=int,nargs=3,required=True)
    run(parser.parse_args())
