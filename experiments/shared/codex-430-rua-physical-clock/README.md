# 430 · 取图期间仿真是否真的在走？

第三方接入顺序：[423](../codex-423-rua-adapter-preflight/) 接口 → [428](../codex-428-rua-stream-clock/) 无设备接收器 → **这里**的人工动力学。都不产生任务分。正式评测还需独立登记、固定宿主、真实首图准入及独立回放。

仓库根目录，Python 3.10+，仅标准库读[封存示例](slider.json)：

```sh
python -B -I -S experiments/shared/codex-430-rua-physical-clock/fixture430.py --verify experiments/shared/codex-430-rua-physical-clock/slider.json 40154f2453b6e083bc07d89917b0fc02e3c60adafa388bef5cf1eb0fdf63f584
python -B -I -S experiments/shared/codex-430-rua-physical-clock/test430.py
```

自己做一次人工滑块联调（3.10.22、MuJoCo 3.4.0、NumPy、GLFW，需可用 OpenGL，限可信本地测试进程）。实际时序会变，不要覆盖示例。

```sh
python -B -I experiments/shared/codex-430-rua-physical-clock/fixture430.py --new my-slider.json
```

- [宿主](../../../scripts/vla_diag_rua_physical_clock.py)在同一物理拍更新两个相机各自的场景，并拷贝白名单本体。仅当前请求能读这个快照；GLFW 线程不读任何推进中的 `MjData`，两路策略仅收一次封包。验证：冻结后移动滑块，两个相机与前视分割都仍等于原串行图，再取景两个相机都变化。实际控制时首图与分割资格也必须在第一次策略调用之前成立。分割不交给策略。
- 第 `i` 个接受点为 `i × 50 ms`，`i=1..280`。回复以物理宿主确认收到为准，整块不能追溯生效。`writes_ns` 与 `confirmed_ns` 分别为发往物理回调和回调返回；两者必须严格按序同时落在该点开始的 50 ms 窗内。第 280 拍只允许完成，不再发新请求。`loop_ns` 含最后一拍确认，`drain_ns` 另列，仅为回收在途结果。计时零点在第一对视图冻结前，环境初始化和工作进程加载在外。
- [读者](../../../scripts/vla_diag_rua_tick_audit.py)按物理拍枚举预算，不采信工作端自报成功。`pending` 是**未能按时交付的接受点当时所在环节**，不等于把整拍时间都归因给该环节。`render` 含首帧分割、校验；`upper/skill` 是含 IPC 的调用区间；其余排队、打包、调度为 `host`。等待与物理步重叠，绝不能直接相加。技能归还后下一拍若先保持，不报成大脑接管。
- 示例故意慢取图 125 ms、第二次上层等待 170 ms、第二次技能等待 130 ms。共 280 次物理确认：211 直写、60 技能、9 保持，三种延迟各碰到 3 个接受点。3 次交还后各有 1 次下拍直控、再委托、等待。14.0057653 秒结束，最窄确认余量 26.4984 ms。人工滑块只用一个轴驱动物理，七维命令以字节核实；不能外推成七轴机械臂稳定性。
