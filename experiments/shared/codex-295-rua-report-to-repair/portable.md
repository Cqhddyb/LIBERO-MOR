# RUA: from a report to a physical opportunity / 接入及判读

Python 3.10+, standard library, no GPU, model, network, raw robot images or action tapes needed for verification. Unpack in a fresh folder. Run these from that folder:

```sh
python -B -I -S host.py verify
python -B -I -S host.py verify --json
python -B -I -S receiver.py verify
python -B -I -S feedback.py smoke
```

* `host.py` checks the archived decisions and **all** four 42-second physical branches per hand-back. It recomputes the two report-to-repair intersections with a second reader of the four scores and the tick-level data. The CLI summary prints `[captured, available]`, not a confidence interval. `null` means no opportunity. JSON includes development, transfer, both option orders, and early, fresh and stale observations.
* `receiver.py` verifies the additional **development** motion measurements. To evaluate an actual log from your own robot or simulator, see the [two-body guide](../codex-294-rua-receiver-motion/portable.md); use `example` and `measure`. This archive includes only the eight development motion pairs. It cannot infer the motion of a container from an unverified strict finish.
* `feedback.py smoke` runs an external process on artificial frames. Follow the [feedback guide](../codex-290-rua-feedback-guard/portable.md) to replace the worker or bring your own paired frames, prompts and event data. This is an interface test, not a leaderboard. Do not expose evaluation files to an untrusted worker.

### Admitting another feedback supervisor

If you have authorized RGB bytes for the **same** archive, use `feedback.py run dev PROFILE ZIP OUT WORKER...`, then `host.py grade dev PROFILE OUT/answers.json SEAL`. Use the printed answer seal. Repeat with the same profile and fresh output names for `transfer`. The `grade` command accepts only the registered panel and checks every question in order. It returns the **forced** panel only; it does not invent initial tool choices. New logs using `own-run` or synthetic frames have no matching intervention bank and cannot be graded against these physical outcomes.

### Why the denominators and outcomes differ

`forced` uses both measured first placements for each exact request. `selected` keeps the original initial decisions, reports undispatched and unobserved shared-bin choices, then counts credits on measured split prefixes. The original supervisor did **not** decide to regrasp. Under the fixed host rule, only a wrong-bin report triggers a system intervention: move A to the other container, redirect B. Continue selects the matched wait-then-continue branch. Neither, review and invalid have no completion credit and no physical endpoint assigned. `always_keep` ignores the supervisor, `report_stop` does not attempt repair and `host_credit` applies this intervention. All comparable physical branches last 840 ticks at 20 Hz. Do not import the 560-tick success rate here.

`strict` requires the requested final predicates and ten consecutive samples without monitored finger contact. `witnessed` additionally requires sustained direct support, no opposite predicate, and measured transport during each required transfer. A witnessed outcome is **not** a judgement about an agent's training history. No architecture diagnosis or zero-shot score is implied.

**中文**：先看 `wrong.all.n`（确有稳定误投），再看 `reported`（明确报错），最后看 `reported_only_repair / only_repair`（只能靠改派成功的机会中报中了多少）。`paired_loss` 同时检查误改、拒判和未交付。四个角色不能混淆：原始选技、识别错误、宿主触发的固定纠错、最终物理见证。本包不是在线重试，也不是将代理的“叫停”解释为它自主决定重抓。
