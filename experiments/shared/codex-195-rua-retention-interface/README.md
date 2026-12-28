# Did a second skill preserve the first placement?

Measure **hand-back**, **retention at the end** and **joint physical success** separately. A repeated close or a successful return message is not proof that a goal stayed satisfied. This scorer needs only Python 3.10+ and the standard library. No historical model, renderer, network access or simulator required.

## Try a synthetic loss

From the repository root using a fresh folder:

```sh
M=scripts/vla_diag_rua_retention.py
PIN=$(python "$M" demo toy-return)
python "$M" score toy-return --pin "$PIN"
```

In PowerShell:

```powershell
$m = 'scripts/vla_diag_rua_retention.py'
$pin = python $m demo toy-return
python $m score toy-return --pin $pin
```

The toy controller hands back a successful first placement in both orders. The second placement succeeds both times but the first is lost once. Expect `retained=1`, `at_return=2` and one strict success only in reverse. Synthetic traces test the scorer, not any policy.

## Use your own independent judge

1. Create `plan.json` in a new folder following the toy example. Use a SHA-256 for the common physical start (including camera evidence), the joint request (including that start), the two targets **in the original sentence order** (object plus receiver), and the two distinct execution keys `sentence` and `reverse`. Register the policy, interface, clock and control settings in the execution keys. Include every registered pair. Freeze the plan with `python scripts/vla_diag_rua_retention.py freeze MY_FOLDER` before issuing any command. Keep the printed digest independently.
2. Execute each order in a separate reset of the same start. Each arm has **one** physical timeline at 20 Hz, not two resets. Confirm the skill hand-back at tick 280, then carry on to tick 560. Keep the sensor policy and wall deadline fixed. The [host example](../../../scripts/vla_diag_rua_ordered.py) checks individual grants and seven-channel commands. If a write is unresolved, do not retry it or supply a guessed return.
3. Produce `returns.json` **on the evaluator side**, never from a worker's `DONE`. Supply the registered `arm` and `start`, a distinct `motion` receipt digest, actual `return_tick`, `horizon`, and `events` keyed by the same two target digests. Each value is a string of 560 digits, one per tick. Add **1** for the native goal predicate, **2** for direct support by its requested receiver and **4** for finger contact with that target. Also supply `end_contact`: whether any monitored body (not just the two targets) had finger contact in the final ten ticks. Do not reverse event keys when reversing execution order.
4. Run `score MY_FOLDER --pin YOUR_SAVED_DIGEST` using the same script. The scorer rejects missing or duplicated arms, changed starts, malformed labels and unknown budgets. It verifies submitted structure and consistency, **not** model identity, physical truth, command fidelity, actual camera costs, or deployment speed. Bind and audit the original evidence independently. The `submitted` digest identifies the records without depending on file order.

## Interpret the denominators

* A target is locally complete when the ten digits ending at the observation tick are all `3`. `at_return` counts eligible first targets. `retained` means locally complete again at the end, not uninterrupted retention; `lost` means not locally complete at the end. `retention` is `null` when no first target qualified. A first target completed only later receives no retention credit.
* In `endpoints`, left means the first executed skill and right means the second. `endpoints_given_first` restricts that table to eligible hand-backs. In `paired_strict`, left means sentence order and right means reverse. Counts across orders are **paired by joint instruction**.
* `strict` requires both predicates throughout the last ten ticks and no monitored finger contact. It is not inferred from local placement counts. The two criteria differ on support and non-target contact. An order comparison does not measure an autonomous planner's ability to choose an order.

## Reproduce the learned-controller check

This [round trip](roundtrip.json) uses **existing** observations from [22 ordered executions](../codex-194-rua-ordered-learned-skills/README.md). The export verifies that source ledger first (full repository, NumPy and Pillow). The second command runs the portable scorer without importing the repository or any installed packages. Use an unused export path.

```sh
python experiments/shared/codex-195-rua-retention-interface/export195.py --export paired-returns
python -I -S scripts/vla_diag_rua_retention.py score paired-returns --pin 2b239503a2205c7fbc18e92492a90209c584363347728365f6cd7dd711ab2f7f
```

Expected: eight starts, 11 paired requests, 22 first placements at hand-back, 12 still satisfied at the end. Only one second target was locally complete at the end; in that run the first was lost. No order passed strict. This checks interoperability rather than adding a second set of measurements.
