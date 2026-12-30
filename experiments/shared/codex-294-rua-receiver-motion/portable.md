# Did the gripper carry the item, the container or both? / 抓了目标，还是连箱搬走？

Use this check **on the evaluator**, not on the robot policy. It detects one particular way a physical placement predicate can pass without a stable target grasp. This is an extra diagnostic. Carrying a container can be perfectly legitimate for some instructions; do not redefine previously published success or infer intent.

## Run / 本地使用

Python 3.10+, standard library, no network, simulator, model, NumPy or GPU. In the repository use `experiments/shared/codex-294-rua-receiver-motion/receiver.py` instead of `receiver.py` in the commands below. In a ZIP, extract to a fresh folder, then run there. Use a new name for the example.

```sh
python -B -I -S receiver.py verify
python -B -I -S receiver.py example > example.json
python -B -I -S receiver.py measure example.json
```

`verify` rechecks the development ledgers, the first-object hand-back and each four-body result against the smaller two-body interface. **Eight matched pairs are measurements of existing trajectories, not 16 additional trials.** On seven confirmed misdeliveries the reversal of both transfers gave six final predicate successes with no finger contact, of which three passed the additional physical witness. Three were co-transports without a confirmed target grip. This is a fixed privileged geometry controller, four work surfaces, **one** object combination. `verify --transfer` is available only with the completed transfer archive.

`example` is a **synthetic** six-step control, not one of the measured trajectories. The container grip is confirmed on 283; co-transport first appears on 284. The command prints JSON and never sends the data to a model. Standard output contains no coordinates when using `measure`.

## Your own log / 接入任意模型的裁判端

在宿主侧从同一个仿真实例取目标和原容器，不用代理自报。原点是交还时刻，随后每步读一次；不要把物体世界坐标、碰撞或目标谓词发给代理。先在已完成的固定技能上测试，再对真实模型运行。传入同样的 JSON 即可，不依赖物品英文名、左右顺序或动作接口。以下约束是单段运动检测，不是整局成功评分：

* `schema`: `return-monitor-20hz-v1`. `hz`: integer 20. `first_step`, `last_step`: 1-based inclusive physics ticks. N = last − first + 1, at least three. In the measured controls use 281–560 and the anchor at 280. Match actual simulator steps, **not** the number of API calls.
* `target` and `container` each have a different `name`, `xyz` and `fingers`. `xyz` gives the same rigid body's world position in metres, positive z up. Supply the anchor and N post-step samples: N+1 lists of three finite numbers. Never change the body reference point or swap to a newly selected container.
* `fingers`: N digits, one per post-step sample. `0` neither, `1` or `2` one pad, `3` both. `inside_contact`: N digits for the target and original container **at the same step**: `0` neither in nor touching, `1` in only, `2` direct contact only, `3` both. Missing observations are not zeros. The adapter cannot certify the host's sensors, sample times, pose convention or collision bodies.
* `grip` requires bilateral contact for three consecutive samples. `lift` additionally requires the current z position at least 30 mm above the anchor. `carry` also requires horizontal movement of at least 100 mm **on that same tick**. `departed` is a warning at 10 mm 3-D displacement, not a grasp. Event times are absolute post-step indices, or `null` if not observed. Displacements are reported in integer micrometres; comparisons use unrounded values.
* `first_co_transport` requires container carry, target above the same motion thresholds and `inside_contact=3` at once. `co_transport_without_target_grip` additionally requires **no** confirmed three-sample target grip anywhere in this window. It does not rule out a brief touch. Neither a moving box nor a terminal predicate alone suffices. This detector does not cover pushing a box without gripping it, suction grippers, or targets moving below the thresholds.

Keep the original score. Publish `strict`, exclusive direct support, motion evidence and any resulting disagreement separately. The 42-second four-arm comparison is not an extension of the earlier 28-second leaderboard, a real-time speed test, a policy retry or a zero-shot result.
