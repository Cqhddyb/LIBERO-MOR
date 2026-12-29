# Does the first skill still count? / 第一次交还的成功还算数吗？

Offline host check, Python 3.10+, standard library only. Nothing to install. These are public evaluator fixtures, **not policy inputs**. Unpack in a new directory; run from that directory. No model, simulator, weights, network or motion replay.

```sh
python -B -I -S vla_diag_rua_subgoal_cache.py learned --pin 2b239503a2205c7fbc18e92492a90209c584363347728365f6cd7dd711ab2f7f
python -B -I -S vla_diag_rua_retention.py score learned --pin 2b239503a2205c7fbc18e92492a90209c584363347728365f6cd7dd711ab2f7f
```

**Read the same 22 existing, ordered MolmoAct2 executions twice.** In the first command, `by_order.all` gives 22 first placements at the boundary: 4 uninterrupted, 8 interrupted but present again at the end, 10 no longer complete. There were zero simultaneous terminal pairs. Caching the first completion accepts one incorrectly. A rule that refreshes it only after a finger touch accepts none: its false share is undefined. The second command checks the original retention definition, including the separate native strict endpoint. Neither command detects the physical cause of a lost condition.

## Your own host / 接入自己的宿主

1. Generate a toy example in a **fresh** directory: `python -B -I -S vla_diag_rua_retention.py demo example`. Reuse the printed digest with `vla_diag_rua_subgoal_cache.py example --pin DIGEST`. The toy has one missed loss under all three cache rules. Do not treat it as a measurement.
2. Before running your own two ordered skills, prepare a fresh directory with `plan.json` following the toy shape. Each case binds a start (including cameras), request, ordered pair of distinct target identities (object **and** destination), and two distinct arm IDs for sentence and reverse order. Use 64 lowercase hexadecimal SHA-256 commitments; include the model, timing, contact rules and command protocol in each arm identity. Run `python -B -I -S vla_diag_rua_retention.py freeze your_dir` and retain the printed digest outside the folder.
3. Execute each order on a separate reset of the same physical start, with one continuous timeline within each arm. No second reset. Require an independently confirmed switch after tick 280 and total horizon 560 at 20 Hz. Missing, delayed or uncertain returns are **not** valid on this panel. Do not round the time or reissue an unresolved command.
4. Save `returns.json` using the evaluator, not the agent's `DONE`. Each entry has `arm`, `start`, a unique `motion` digest, `return_tick`, `horizon`, `end_contact` (any monitored finger contact with any body during the final ten ticks), and `events`. Keep both target IDs in their original interpretation, including in reverse execution. A target's value is 560 digits: add 1 for the native predicate, 2 for direct receiver contact, 4 for finger contact on that target. A local pass requires the code 3 at **each** of ten consecutive ticks.
5. Use both commands above with `your_dir` and its own digest. Compare `synchronized` to (i) remembering the first result at 280, (ii) permanently latching any ten passing ticks in a row within each respective segment, (iii) refreshing the first result from the terminal window only if a finger touched that object in segment two. Methods (i) and (iii) use the second object's terminal window. TP, FP, FN and TN are relative to synchronized local completion, **not** native strict. `first_bad_offsets` counts ticks since 280; `missing_conditions` records simultaneous missing tests at that first tick. No eligibility means `null`, not zero. Hashes check file commitments, not the honesty of the physical observer.

**中文速查**：第一件在第 271–280 拍连续满足局部判据才进入保持分母。第二段从第 281 拍起逐拍检查，首次失效位置从 1 开始。`uninterrupted` 是一直成立，`recovered` 是中间失效但末十拍重新成立，`lost` 是末窗仍不成立。手指没碰到第一件也不能证明它没动。两件最终同时成立和原生严格成功应分列；不要把两条先后成功的消息相加当作任务完成。示例只测接口和裁判，不给代理排名。
