"""Text-only two-bin negative control. No image, session, simulator or model inputs."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

SCHEMA = 'two-bin-text-lookup-v1'
TEXT = re.compile(r'put the ([a-z][a-z0-9 -]{0,59}) in the (basket|wooden tray) and the '
                  r'([a-z][a-z0-9 -]{0,59}) in the (basket|wooden tray)')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def destination(user):
    parsed = TEXT.fullmatch(user) if type(user) is str else None
    need(parsed and parsed[1]!=parsed[3] and parsed[2]!=parsed[4] and user.count(' in the ')==2 and
         user.count(' and the ')==1,'expected the original split instruction')
    return 'basket' if parsed[4]=='basket' else 'tray'


def fit(examples):
    """Each source item contains the measured wait/retry outcomes at the requested B, in that order."""
    counts = defaultdict(lambda:[0,0,0])
    for user,wait,retry in examples:
        destination(user)
        need(type(wait) is type(retry) is bool,'both source arms required')
        row = counts[user]
        row[0] += 1
        row[1] += wait
        row[2] += retry
    need(counts,'no source observations')
    policy = dict(schema=SCHEMA,retry=sorted(user for user,(_,wait,retry) in counts.items() if retry>wait))
    return policy,dict(counts)


def decide(user,policy):
    """The policy contains only the exact strings for which retry won. All other strings wait."""
    need(set(policy)=={'schema','retry'} and policy['schema']==SCHEMA and type(policy['retry']) is list and
         all(destination(s) for s in policy['retry']) and policy['retry']==sorted(set(policy['retry'])),
         'invalid lookup')
    return dict(first='retry' if user in policy['retry'] else 'wait',second=destination(user))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--policy',type=Path,required=True)
    cli.add_argument('--instruction',required=True)
    args = cli.parse_args()
    print(json.dumps(decide(args.instruction,json.loads(args.policy.read_bytes())),sort_keys=True))
