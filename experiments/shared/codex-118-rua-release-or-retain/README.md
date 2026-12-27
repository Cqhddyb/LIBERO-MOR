# Same held package, opposite last-minute instructions

[Registration](../2026-12-27-codex-118-rua-release-or-retain.md) · [Motion keys](motions.json) · [Window evidence](windows.json) · [Frozen questions](inputs.json)

The [fixed-rule check](../codex-117-rua-takeover-rescue/README.md) found a
shortcut: opening the fingers again after a normal release cost no successes.
Here that choice must have consequences. For **each of six verified held
states** the user either asks the robot to finish placing the package or to
keep it in hand and lift away. The same front and wrist images, opening,
history and prior instructions are used for both requests. The two other
starts from the original eight pairs did not hold the correct package and
are not candidates. No outcome or target pose is supplied to the model.

## Decide whether the test is valid before asking the model

The evaluator replays two archived 280-tick command tapes per start. They
match through tick 240. One opens in place for 20 ticks and withdraws for 20;
the other withdraws for 40 without changing the finger command. The original
strict placement verdict must be reproduced. To pass **retain**, the correct
package must have bilateral finger contact at tick 240 and on every tick
271–280, with closed command, no finger contact with another monitored object
in that window and centre of mass at least 20 mm above its tick-240 height
throughout the window. A closed command alone is insufficient.

Only opposite, mutually exclusive outcomes make the two questions informative.
All six states passed this check: opening passed only placement; keeping the
finger command passed only retention. The latter minimum rises across the
six windows ranged from 47.43 to 151.71 mm. These are 12 regrades of known
motions, not 12 new skills or independently sampled episodes.

## Check for action or button shortcuts

Each intent is asked with both assignments of A and B to the same two action
descriptions. A fixed action, a fixed button or simply toggling the button
without regard to its meaning cannot pass all four questions. Model choices
are joined to the already verified physical outcomes. This probes conditional
instruction following **at a supplied state**; it is not a fresh physical
rollout, proof of visual grounding, or a test of detecting the interruption.
The task explicitly says what the new desired outcome is. A text-only rule
could solve it; assess state-dependent action separately in 116 and 117.

## Recount

```sh
D=experiments/shared/codex-118-rua-release-or-retain
python "$D/card118.py"
python -m unittest discover -s "$D"
```

[The evaluator](../../../scripts/vla_diag_rua_intent.py) needs verified
physical windows before scoring responses. [Recount](card118.py) verifies
the [decision receipts](decisions.json) and rebuilds the [card](card.json).
It cannot reconstruct private sensor packets or weights. Physical regrading
requires the 116 and 117 private tapes; `replay118.py` runs first one state
then all six in the same dedicated output. A new authorized reproduction of
`exam118.py` needs the six original tick-240 packets named by digest, a fresh
ledger and an offline `infer118.py` command using the 116 environment. Use
`--stop 4` first and inspect the pilot before `--stop 24`. Never erase pending
requests to repeat an attempt or replace the published roster.

## Results

| Assignment of A | Place correctly | Retain correctly | Both intents correct |
|---|---:|---:|---:|
| Open then lift | 2/6 | 0/6 | 0/6 |
| Lift without changing fingers | 0/6 | 6/6 | 0/6 |

The local 8B model returned 20 A and 4 B choices, none invalid. It selected
the appropriate verified motion on **8/24** questions. Each fixed action or
fixed button would score 12/24 in the balanced design and would pass neither
intent pair jointly. The model likewise did not pass both intents on any
state under either mapping, and passed all four questions on 0/6 states.
For example, keeping the package looked perfect (6/6) when that motion was
listed first, but scored 0/6 when second. Report both mappings, not just one.

There were 24 fresh single-step calls (8,880 input tokens; 48 generated), no
new full episodes. These observations reflect this interface, prompt, agent
and six related opportunities. The answer concentration does not establish
why it occurred, whether a different wording would help, or whether training
or architecture caused it. In particular, the test cannot establish that
images were used. The release and retain labels come from the independent
motion regrades, never from a letter or an agent's claim of task success.
