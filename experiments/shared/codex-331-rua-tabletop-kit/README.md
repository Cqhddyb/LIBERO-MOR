# Four-table RUA: one-command offline audit / 一条命令复核四桌面实验

[Registration](../2026-12-31-codex-331-rua-tabletop-kit.md) · [Instructions inside the ZIP](portable.md) · [Release SHA-256](archive.json) · [Named sources](sources.json) · [Paired result](../codex-330-rua-tabletop-paired-peers/README.md)

**拿到 ZIP 后**：先核对下面公布的 SHA-256，再解压到空目录。在解压后的目录用 Python 3.10+ 执行 `python -B -I -S verify.py`。不需要整个代码仓、显卡、仿真器、网络或安装包。`exercise` 是模拟对话，`controls` 核对控制条件，`pilots` 从双端原件重算实测和配对图。接入自己的 322 记录时用 `participant --help`，把输入、输出留在包外。不能把控制组算成模型，也不能据此声称重跑过现场。

## Build from this checkout

```sh
D=experiments/shared/codex-331-rua-tabletop-kit
python -B -I -S "$D/bundle331.py" rua-four-table-audit.zip
python -B -I -S "$D/bundle331.py" --verify rua-four-table-audit.zip
python -B -I -S -m unittest discover -s "$D"
```

Use a new output path. Both commands build from exactly 118 named public inputs, normalize checkout line endings (not compressed bytes), verify their hashes and run the entry point in a clean temporary directory. The second compares the supplied ZIP to the trusted rebuild without extracting the supplied file. The bundle includes a readme, the inventory and an entry point in addition to the 118 files. No weights, images, action arrays, model outputs beyond the public receipts, simulator assets or checkout history are needed. A few frozen source files are protocol dependencies; the kit is not a live host.

**Expected ZIP:** 3,242,438 bytes, 121 files, SHA-256 `7155bf9148a7e8a5ec72f4249f1ad70b913415dcc552681e92b343cbdec391bd`. Use this trusted, external digest before opening the archive. Built byte-for-byte identically with CPython 3.10 and 3.14. Keep the ZIP outside the extracted tree.

The default command reproduces the [328 reference report](../codex-328-rua-tabletop-audit/README.md) and independently checks both [2B](../codex-329-rua-tabletop-small-peer/README.md) and [8B](../codex-330-rua-tabletop-paired-peers/README.md) CPU pilots, including matching observations and rebuilding the SVG. For this release the paired comparison starts `0f2a0eb8624eed6b`; the controls start `c518451c1c19e16e`. They have distinct roles and denominators. The four-table pilots are one object pair, not model scores on the 640 remaining positions. The [live protocol](../codex-322-rua-tabletop-participant/README.md) is separate. Retain the third-party notices and original terms.
