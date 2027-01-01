# 异长动作块自检 / Unequal-horizon RUA wiring check

从仓库根目录运行（Python 3.10+、NumPy）。只用人工数据、真实本地适配器子进程、逐拍写入窗口和字节接收器。不是沙箱，**不要传入会驱动机器人、发真实模型请求或消耗正式试次的代码**。

```bash
python -B -I scripts/vla_diag_rua_native_window.py --demo --text
python -B -I experiments/shared/codex-447-rua-unequal-horizons/test447.py
python -B -I scripts/vla_diag_rua_native_window.py --upper brain.py --direct-width 10 --skill motor.py --skill-width 12 --require-hybrid --text --out new-check.json
```

`Policy.reset()` 在新进程中调用一次。上层 `predict(obs)` 可以返回 `None` 委托，或返回本端完整的 `numpy.float32[direct_width,7]`。技能只返回 `numpy.float32[skill_width,7]`，不能继续委托。每端的块长各为 1–20；连续七维均须有限且在 `[-1,1]`，包括最后不会写入的尾部。只直控时省去 `--skill`、`--skill-width`、`--require-hybrid`。两端只读同一份六字段观测（英文指令、前视和腕视 RGB、末端位置、四元数和夹爪位置），不接触宿主时钟、写入票或剩余拍数。

## 应该看到什么

[示例的确定性输出](demo.json)去掉 `ns` 和 `startup_ns`，不把机器耗时当测试常数。人工夹具从合成本体恢复绝对拍号，生成同一连续序列；独立按拍还原七个分量。四路 280×7 送达带的 SHA-256 均为 `4438de408e780de731b2dbb554f7982db0ed6d34b3c87a4842f0b26ee9029b56`，其中 278 拍夹爪不是 −1、0、1。`proposed` 是包含被裁尾部的提案摘要，不要求等于 `applied`。

|人工路由|直控/技能实际拍|最后交付/返回块长|交还 → 直控/再委托/预算尽|相机实采 + 复用|
|---|---:|---|---:|---:|
|仅直控|280/0|直控 10/10|0 → 0/0/0|56 + 0|
|仅委托|0/280|技能 4/12|24 → 0/23/1|48 + 48|
|先直控再交替|130/150|技能 6/12|13 → 12/0/1|52 + 26|
|先技能再交替|124/156|直控 4/10|13 → 13/0/0|52 + 26|

最后一块只给实际剩余拍数的票。`returns` 是交还事件，`next_direct` 是下一块确实直写；`--require-hybrid` 至少要求一次后者。相机每次决策仅采两张，委托时使用同包，不代表不同调用频率有相同的总采样数。`ns.loop` 包括两端等待、相机和其他开销，不再加一次；启动单列。若需要统一上层决策频率，必须另控查询策略，不能只看 280 拍这个总数。

**Scope.** This is an offline compatibility check, not permission to submit mixed-width official runs. A single synthetic command sequence tests delivery, not the behavioral equivalence of two policies. No task, simulated outcome or real-time score is produced. See [the RUA guide](../../../docs/vla_diag_rua_start.md) for the unchanged registered protocols.
