"""Convenience entry point for a separately registered reproduction. Trusted argv only."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from card150 import fresh
import exam150 as e


def arguments(text):
    value = json.loads(text)
    if not (type(value) is list and value and all(type(x) is str and x for x in value)):
        raise argparse.ArgumentTypeError('expected an argument vector')
    return value


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path,help='coordinator ledger; must not exist before pilot')
    ap.add_argument('--model',type=arguments,required=True,help='complete infer116.py command, JSON list')
    ap.add_argument('--physics',type=arguments,required=True,help='live150.py command through --source BANK, JSON list')
    ap.add_argument('--phase',choices=['pilot','transfer'],required=True)
    ap.add_argument('--pilot-pin',help='canonical SHA-256 of your pilot, without LF')
    a = ap.parse_args()
    e.need(not {'--pin','--phase','--replay'}.intersection(a.physics),'unexpected dispatch option')
    argv = [*a.physics,'--phase',a.phase]
    if a.phase=='transfer':
        pilot = fresh(a.root,'pilot')
        e.need(e.sha(e.encode(pilot))==a.pilot_pin,'inspect and commit pilot first')
        argv += ['--pin',e.verify(pilot,0)]
    e.run(a.root,a.model,argv,phase=a.phase,pilot_pin=a.pilot_pin)


if __name__=='__main__':
    main()
