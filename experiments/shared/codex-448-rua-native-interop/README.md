# 原生 VLA 接作 RUA 技能：先对齐输入与连续动作

适用范围仅为本仓库的两种**工作进程已解码**的约定：Atlas RUA 图像首行为顶行；原生 LIBERO 策略线格式首行为底行。不要把它当作所有模型的通用旋转。用原生策略配套的预处理器，不能把它内部的训练期旋转再手工做一次。

从仓库根目录接入一个可信的离线技能，要求 NumPy：

```python
from scripts import vla_diag_rua_native_codec as codec

# rua_obs is the public six-field observation, not a simulator dictionary.
def predict_skill(rua_obs, native_policy):
    obs = codec.convert(rua_obs, source=codec.RUA, target=codec.NATIVE)
    return codec.actions(native_policy.predict(obs), horizon=10)
```

- 这里假设该策略的 `predict` 已经输出归一化的 `float32[10,7]` 末端增量和连续夹爪。块长要换成自己的真实值。转换器不猜测坐标、单位或正负号，不做限幅或离散化；不接受特权字段。不是新的 GPU 调度器或正式宿主。
- 前视、腕视各为 `uint8[256,256,3]`，只反转行序，不倒换列、相机或 RGB。三段本体是 `float32[3]` 末端位置、`float32[4]` 四元数和 `float32[2]` 手指位置，保持顺序。英文指令原样保留。原生 JSON 数字在原工作进程中已转为 float32，这里不宣称两种原始序列化字节相同。
- 在进程接受的输入类型上，错误的行序不能从一次失败推断，必须比对输入。同理，动作改变不等于任务成绩必然下降。先通过[异长动作自检](../codex-447-rua-unequal-horizons/README.md)，再按正式宿主实际支持的范围注册。

## 离线结果与证据边界

```bash
python -B -I -S experiments/shared/codex-448-rua-native-interop/read448.py --expect 8fcbb44fb9efd71032c8c2b3ee1cbedbf4519c806357cafdab326fddc53f11c7
python -B -I experiments/shared/codex-448-rua-native-interop/test448.py
```

**只使用一条已封原生实写轨迹，不是 RUA 独立执行。** [原件](../codex-446-atlas-native-lift/README.md)中 28 包经过原生→RUA→原生转换后，指令、两张图与九个本体分量逐一相同。省略反向行序变换时，前视 28/28、腕视 28/28 与原模型输入不符。离线让两端各读一次，112 次请求只读 56 个图数组，另外 56 次缓存复用。没有测量仿真渲染加速比。

连续路径保持已执行的 280×7 个 float32 分量。对同一数据离线施加人工三档量化（半值远离零），有 1,952/1,960 个分量改变：平移 840/840、旋转 840/840、夹爪 272/280。这里统计数值有无变化，不是误差大小或碰撞、掉物、成功率变化。既没有把量化指令送入物理引擎，也没有再请求模型。

`private448.py` 供组织端用原始收据、原图和动作核对。公开 `read448.py` 仅从脱敏计数和承诺核验 446 来源、每包身份、数据结构及总数，不从摘要重建像素或动作。每个分量不是独立实验样本。人工三档对照并非对外部系统的实现描述。
