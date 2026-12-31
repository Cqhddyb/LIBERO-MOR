# Who is the robot waiting for?

[Registration](../2026-12-31-codex-345-rua-hybrid-budget.md) · [Read a new quartet](../../../scripts/vla_diag_rua_hybrid_budget.py) · [Per-decision ledger](budget.json) · [Original physical test](../codex-341-rua-physical-pipes/README.md)

**只给写入动作的一方记时，会漏掉真正的决策等待。** 在已核的 8 条双进程轨迹里，机器人一共等了 2.267 秒。其中 0.753 秒等到最终写入的动作，另有 **0.915 秒**等到上层决定把这一段交给技能。其余 0.599 秒的回复虽未影响此刻的写入选择，也全部计入原限时。这里拆的是完整回复耗时，不能推断单独执行选路运算需要多少时间。

The clearest contrast is **B versus D**. In the fixed-skill control, 56 upper replies could never select the writer. In the takeover arm, 43 upper replies did not write commands but could have taken control. Their waits account for **80.2% of the takeover arm's worker waiting**, not 80.2% of the experiment or a removable cost. Treating all non-writers as unused would put two very different kinds of work in the same bucket.

## Use on your own Open Control host

Keep the [one-read acquisition](../codex-333-rua-open-control/one_read333.md) receipts for **all four permissions**, including the two control arms. The host takes one fresh camera pair per decision, sends the same immutable input to both workers and applies exactly one ten-step proposal. Only the organizer should have this log. Retain the registration digest before the run and capture digest independently after collection. Do not regenerate them from an untrusted submission. To test the file format first:

```sh
D=experiments/shared/codex-333-rua-open-control
python -B -I "$D/single_example333.py" --out fresh-quartet.json
# Use the example's printed plan and seal for this synthetic demonstration only.
python -B -I scripts/vla_diag_rua_hybrid_budget.py fresh-quartet.json --plan "$PLAN" --seal "$SEAL" --text
```

Omit `--text` for per-decision JSON. Python 3.10+ with NumPy, no GPU. An interrupted arm remains spent and must be reported separately; never retry it or compare surviving arms. A quartet without valid timing, state, delivery or grant evidence does not get this breakdown. A valid report verifies consistency, **not** clock honesty, causal speedups or the physical outcome.

## Classify two replies, not two copies of the policy latency

For a decision at tick *t*, keep the earlier history and both actual proposals fixed. Flip only the upper worker's `delegate` bit in the permission rule. No alternate action is executed.

| Permission | Opening of a 20-tick window | Second decision, 10 ticks later |
|---|---|---|
| A direct | Upper always writes | Upper always writes |
| B fixed | Skill always writes | Skill always writes |
| C hybrid | Upper can select the writer | Opening writer keeps control |
| D takeover | Upper can select the writer | Upper may retake a skill window; cannot give up a direct window |

Each reply has one accounting role. `writer` supplies the applied command, including when the upper also selects itself. `upper_route_only` is an upper response that **can select the writer but leaves control with the skill**. The host waited for the whole response, not a measured subroutine inside the model. `neither_now` is the other reply when it supplies neither the chosen command nor a writer-changing decision at this instant. A worker might still update its memory. All replies count against the original measured budget. A vote can change the writer without changing any float32 command; the two counts are separate.

## Physical example: two resets, four permissions per reset

| Arm | Writer replies / ms | Upper route only / ms | Neither now / ms | All waits (ms) | Votes able to change writer → command |
|---|---:|---:|---:|---:|---:|
| A direct | 56 / 468.940 | 0 / 0.000 | 56 / 76.433 | 545.373 | 0 → 0 |
| B fixed | 56 / 79.046 | 0 / 0.000 | 56 / 452.745 | 531.791 | 0 → 0 |
| C hybrid | 56 / 117.702 | 22 / 489.475 | 34 / 52.532 | 659.709 | 28 → 7 |
| D takeover | 56 / 87.765 | 43 / 425.035 | 13 / 17.132 | 529.932 | 50 → 8 |
| Total | 224 / 753.452 | 65 / 914.510 | 159 / 598.843 | 2,266.806 | 78 → 15 |

There were **78** decisions where the upper vote determined the current writer: 65 delegated and 13 selected direct control. Only **15** had different proposed command bytes. In layout 0 the upper vote could change the writer on 42 decisions and the commands on **none**. The other layout accounts for all 15. This is a local check of available choices, **not** 15 observed takeovers, 15 recoveries or 78 independent trials. The permission schedule itself changes the number of such opportunities.

All 143 skill grants were returned on time. The 224 camera pairs and 448 actor replies contributed to **30.169 s** of control for 112 simulated seconds. This includes **7.365 s** for camera acquisition and checks, **0.064 s** of other packet work, **2.267 s** of worker waiting, **20.444 s** dispatch and **0.030 s** remainder. The card reconciles these exactly in nanoseconds before rounding. Camera and waiting account for 24.41% and 7.51% of the measured control interval, respectively. Serial host waits include transfer and scheduling; they do not measure the cost of the delegate bit in isolation.

Camera time is **inside** packet preparation. Count camera + remaining packet work + the three waiting components + dispatch + other exactly once. The simulator clock is separate. Timings include host and pipe activity, not just inference. Worker setup, exit and independent replay are not the control interval. The two inputs were used for fitting. No successful placements, new trials, new declarations, or comparison of deployment rates. Subtracting an unselected worker's time would describe neither this test nor a measured single-worker deployment.

## Verify

```sh
D=experiments/shared/codex-345-rua-hybrid-budget
python -B -I "$D/recount345.py"
python -B -I -S "$D/audit345.py"
python -B -I -m unittest discover -s "$D"
```

The first command verifies the original physical and acquisition receipts before re-projecting. The second counts each permission with a separate rule table and only the standard library. Both inspect existing evidence, not pixels, a new simulation, or a live model.
