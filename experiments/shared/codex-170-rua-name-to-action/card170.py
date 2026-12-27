"""Rebuild the same-planner action comparison from both authenticated 168 sessions."""
import rule170 as rule
from rule170 import HERE, encode, held, need, session
import card168 as source


def build():
    source.check()
    a, b = source.load()
    return {m: rule.score(held.cli.transcript(a[m]['rows'] + b[m]['rows'], session))
            for m in source.x.MODELS}


def checked():
    results = build()
    need(encode(results)+b'\n' == source.skill.raw(HERE/'card.json'), 'changed rule comparison')
    return results


def display(results):
    for m, report in results.items():
        print(m)
        rule.display(report)


if __name__ == '__main__':
    display(checked())
