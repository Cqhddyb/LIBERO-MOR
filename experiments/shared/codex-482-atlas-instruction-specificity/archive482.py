"""Reconstruct two closed examples. Never starts a simulator or a policy."""
from pathlib import Path
import argparse
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-348-atlas-repeat-paths')]
import archive348 as source
import vla_diag_atlas_specificity as spec
from vla_diag_atlas_outcomes import encode, pin, read, require

PROFILES = 'e2f7df5a1e423a2c508dba464daf62acd36c7521f5694947131dc2e4d0ebec87'


def subset():
    graph = read(HERE.parent/'codex-298-atlas-partner-triangle/plan.json')
    require(pin(graph) == PROFILES, 'profile roster changed')
    by_receiver = {symbol: [f"atlas-transfer-v1--{scene}--s{level['layout']}" for level in graph['levels']
                            if level['symbol'] == symbol for scene in level['edges']] for symbol in ('p', 'r')}
    kept = set(by_receiver['p'])
    require(len(kept) == len(by_receiver['p']) == len(by_receiver['r']) == 153 and
            kept == set(by_receiver['r']), 'not the matched profile intersection')
    return kept


def rebuild():
    plan, events = source.inputs()
    kept = subset()
    card = spec.score(plan, source.PLAN, events, source.EVENTS, source.singles(), profile_starts=kept)
    require(card['excluded_joint'] == 674 and all(peer['full']['starts'] == 205 and
            len(peer['surfaces']) == 6 for peer in card['peers'].values()), 'different roster')
    return dict(card, profile_roster=PROFILES)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    card = rebuild()
    target = HERE/'card.json'
    if args.write:
        with target.open('xb') as f:
            f.write(encode(card)+b'\n')
    require(encode(card) == encode(read(target)), 'published example changed')
    spec.display(card)
