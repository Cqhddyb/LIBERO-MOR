# Codex 101 · How much of the isolated test applies online?

**Post-hoc audit**, not another run. [Registration](../2026-12-27-codex-101-rua-release-overlap.md) · [20-pair report](overlap.json) · [Code](../../../scripts/vla_diag_rua_audit.py)

Compare [099](../codex-099-rua-atlas-release-feedback/README.md) (8B asked on
historical 2B paths) to [100](../codex-100-rua-atlas-8b-live/README.md) (8B
controls the full episode). Only the intact 099 observations are relevant.
The registration followed the 099 analysis and the first 8 online trials.
No additional physical runs, decisions or scores are created.

| Opportunity at the release decision | Start 1 | Other starts | Total |
|---|---:|---:|---:|
| Both eligible | 2 | 12 | 14 |
| Only the 2B prefix was eligible | 1 | 0 | 1 |
| Only the 8B prefix was eligible | 0 | 4 | 4 |
| Neither | 1 | 0 | 1 |
| Exact context on both sides / shared eligible | 2/2 | 12/12 | 14/14 |
| Both choices reproduced / exact | 2/2 | 12/12 | 14/14 |
| Interrupted strict agrees with same-action physical fork | 2/2 | 12/12 | 14/14 |
| Reached, retried and passed strict / isolated RETRY | 0/1 | 7/7 | 7/8 |

Matching the condition alone is insufficient. The audit checks original case
identity, the same 031 release opportunity test and, at tick 240, command and
state prefixes, both RGB hashes, measured opening, rendered prompt and whole
request digest. Each side has its own denominator. Agreement with a fork also
requires an identical legal tool choice. On the 14 shared pairs all 28 choices
were reproduced, **including wrong ones**. This is reproducibility on the
same inputs, not 100% recovery or a generalisation estimate.

Of eight isolated fault retries, the full policy reached seven identical fault
states, retried and succeeded. In the remaining case it selected the wrong
package upstream. Four new opportunities appeared where the old route had
failed. None of those four was recovered. This is why 8/15 on isolated
faults and 7/20 online use different populations.

```sh
python scripts/vla_diag_rua_audit.py
python -m unittest discover -s experiments/shared/codex-101-rua-release-overlap -q
```

The check reconstructs the 031, 099 and 100 inputs and compares the public
cards and report. It does not re-execute private image acquisition or physics.
