# Seppia v0.8 中文使用指南

适用于 NVIDIA Orin，运行环境为 Linux AArch64、SM 8.7、CUDA 12.2 和 Ubuntu 20.04 ABI。

这是经过修改的 Seppia，采用 **[Business Source License 1.1](LICENSE)**。用于生产环境前，请阅读许可条款和[第三方声明](THIRD_PARTY_NOTICES.txt)。安装包不含模型权重。

## 最新候选发布版：v0.8.3-orin-rc1（基于 v0.8.3-orin25）

`v0.8.3-orin-rc1` 基于上游 [`sfumato-ai/seppia@2db56b2d`](https://github.com/sfumato-ai/seppia/commit/2db56b2d330acfe5388029bdbba344bc5858c920) 与 Orin SM87 实测版本 `v0.8.3-orin25`（commit [`d09edccd`](https://github.com/laoguodong/seppia-orin-sm87/commit/d09edccd31bedab5ccd9c94b0ac9db608fe64b74)，构建 [Run 51797802278](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51797802278)），在速度与长上下文统一内存余量上均已反超线上 `v0.8.0-orin2`。

- **发布页**：[v0.8.3-orin-rc1 Release](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin-rc1)
- **推荐启动参数**：`--ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M`

### 与线上 `v0.8.0-orin2` 板端实测对比

| 指标 | 线上 `v0.8.0-orin2` | **`v0.8.3-orin-rc1` (`orin25`)** | 变化 |
|---|---:|---:|---:|
| 5 场景平均解码速度（tok/s） | 106.02 | **107.20** | **+1.18 tok/s** |
| `r=1` 全模型前向耗时 `sum`（ms） | 20.730 | **20.274** | **-0.456 ms** |
| `r=1` 输出层 `head` 耗时（ms） | 1.574 | **1.452** | **-0.122 ms** |
| `m1_avg` 单步均耗时（ms） | — | **21.17** | `m=1` 3-plane 融合实测 `-0.190 ms/call` |
| `pruned_unembed` 误回退 | — | **`fb=none`（0 回退）** | 消除 `post_close_ban` 回退 |
| `POST_LONG` 剩余 `MemAvailable` | ~1.35 GiB | **2.145 GiB** | **约 +810 MiB**，`evict=0` |

### `v0.8.3-orin-rc1` 默认参数与内置优化

- **输出层零回退与 `m=1` 三平面融合**：通过 `single_banned_token()` 快速路径解决 `ThinkingBudgetConstraint::Phase::post_close_ban` 触发 `dense_lm_head` 误回退（`fb=none`）；默认开启 `SEPPIA_ORIN_M1_PLANE012=1`（设为 `0` 可回退 2-plane 对照），将 `m=1` 路由至三平面融合流水线 `pass1_plane012 + filter<3> + refine_plane3`，消除多余 `refine_plane2`。
- **MoE 与投机解码默认参数**：`SEPPIA_ORIN_IQ4_UP=3`，DFlash2 默认 `step_cost=0.080`、`c0=0.76`、`p0_min=0.48`、`cum_floor=0.38`、`ema_gate=1.80`。
- **Direct-PLE 与统一内存保护**：默认启用 `split_ple=true`、`warm_ple_anchor_cache_async`、`skip_fuse_wl=true`、`q4_smem=on`、`step_graphs_.max_entries=12`、`ckpt_slots=4/28`，维持 `Swap=0` 下长文 `nvmap_used <= 26,110,000K` 与 `GLIBC <= 2.31` 兼容。

## 选哪个版本

在 32 GB Orin 上，**IQ4_XS 权重重排 + Quant Mind** 使用同一套 Qwen4 35B A3B 主模型，两次正式测试的解码中位数分别为 **79.90 和 79.84 tok/s**。合并 24 次单请求解码后，中位数为 **79.84 tok/s**，比上一版 IQ4_XS 优化高 2.68%，比同期 v0.7 高 11.69%。目前尚未稳定超过 100 tok/s。

| 运行配置 | 所需程序 | 解码中位数（tok/s） | 热请求耗时中位数（ms） |
|---|---|---:|---:|
| [IQ4_XS 权重重排 + Quant Mind](deploy/seppia-serve-quant-mind-iq4.service) | v0.8.0-orin2 | **79.84** | **359.13** |
| [上版 IQ4_XS + Quant Mind](https://github.com/laoguodong/seppia-orin-sm87/tree/d336594c3ecf8a777ef732913212edf458791436) | d336594 | 77.76 | 368.94 |
| [Quant Mind](deploy/seppia-serve-quant-mind.service) | v0.8.0-orin1 | 76.50 | 374.33 |
| [Swift](deploy/seppia-serve-swift.service) | v0.8.0-orin1 | 74.57 | 393.00 |
| [原始配置](deploy/seppia-serve.service) | v0.8.0-orin1 | 72.67 | 406.12 |

每行都有独立的 v0.7 对照。Swift 做了一次四轮测试，其余配置各做了两次。各次测试的输入、基准值和质量分数见[实机测试报告](docs/BENCH_V080.md)。

## 七场景实测（tok/s）

| 测试场景（输出上限） | v0.7 原配置 | v0.8 orin1 + QM | v0.8 orin2 优化版 + QM | 优化版较 v0.7 | 优化版较 orin1 |
|---|---:|---:|---:|---:|---:|
| 中文冷启动（256） | 66.10 | 69.88 | 72.52 | +9.7% | +3.8% |
| 中文热请求（256） | 74.45 | 73.42 | 76.51 | +2.8% | +4.2% |
| 代码生成（256） | 119.85 | 115.05 | 121.60 | +1.5% | +5.7% |
| Agent 思考（384） | 133.73 | 133.14 | 141.70 | +6.0% | +6.4% |
| 数学推理（384） | 128.46 | 130.51 | 138.05 | +7.5% | +5.8% |
| 4K 预填充 / 解码（128） | 2,052.2 / 50.12 | 2,171.1 / 53.14 | 2,212.4 / 54.72 | +9.2% | +3.0% |
| 视觉问答（128） | 120.89（0.210 秒，3/3） | 148.50（0.217 秒，3/3） | 156.87（0.210 秒，3/3） | +29.8% | +5.6% |

优化版三轮解码都超过 100 tok/s 的场景有代码生成、Agent 思考、数学推理、视觉问答。QM 为 Quant Mind 草稿模型。4K 一行依次列出预填充和解码速度，视觉括号内为首 token 延迟和答对次数。百分比按解码速度计算。

**已知限制**　三个配置的 4K 回复在重启后均有变化，其余六项同版一致。Agent 输出需去掉代码围栏才能直接解析为 JSON。中文、代码和数学达到输出上限，速度包含思考 token。[查看每轮速度、实际生成长度和复现方法](docs/BENCH_V080.md#seven-scenarios)。

## 在 Orin 上启用 IQ4_XS 优化

1. 从 [v0.8.0-orin2 发布页](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin2) 或 [main 构建记录](https://github.com/laoguodong/seppia-orin-sm87/actions/workflows/build-orin.yml?query=branch%3Amain) 下载已成功的构建，确认 `BASE_COMMIT.txt` 的 `version` 为 `v0.8.0-orin2`，或按下方说明自行编译。已发布的 [v0.8.0-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin1) 程序不支持新开关。
2. 单独准备 [Quant Mind 草稿模型](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50)，按[报告中的校验值](docs/BENCH_V080.md#quant-mind-uncensored-agent-profile) 核对文件。
3. 使用 [IQ4_XS 服务模板](deploy/seppia-serve-quant-mind-iq4.service)，按本机情况修改用户、用户组、工作目录、动态库、程序、主模型、PLE 分片、视觉投影和草稿模型路径。模板仅监听 `127.0.0.1:8080`。
4. 确认模板中有 `SEPPIA_ORIN_IQ4_UP=3`。这项优化让同一线程束共享输入读取，并用整数归约合并部分和。主模型权重、每个 token 的 8 个专家以及浮点累加顺序都保持不变。设为 `0` 可关闭这两项计算优化。新版还会在加载模型时自动重排 IQ4_XS 索引，不改写 GGUF 文件。要对照重排前的表现，请使用 [d336594 构建](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51249494426)。
5. 启动时检查日志中是否有 `pruned_unembed=ready` 和 `shortlist=prefix`。实测在启动前至少有 26 GiB 可用 nvmap 内存，Direct PLE 缓存为 2048 MiB，KV 格式为 Seal4，上下文上限为 262144 token。内存不足时可降低上下文上限，并重新测量性能。

两次测试各 108 条回复都与上一版 IQ4_XS 一致。四次质量检查均为 22/32，保留了 v0.7 答对的全部 21 题。在另外 12 项中英文任务中，冷请求解码中位数为 83.95 tok/s，3 项连续两次超过 100 tok/s。[逐项数据和测试限制](docs/BENCH_V080.md#iq4-packed) 可帮助判断对实际任务的收益。

## 校验并运行发布包

从 GitHub 下载 [v0.8.0-orin2 发布包及校验文件](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin2)，放在空目录中执行以下命令。

```sh
sha256sum -c seppia-orin-sm87-linux-aarch64.tar.gz.sha256
tar xzf seppia-orin-sm87-linux-aarch64.tar.gz
sha256sum -c SHA256SUMS.txt
./seppia-orin-sm87/bin/seppia --help
```

要复现实测配置，请用包内的 `deploy/seppia-serve-quant-mind-iq4.service`，并准备匹配的草稿模型。仅替换程序不会启用所有调优参数。下列历史配置的数字均来自 v0.8.0-orin1。

- **原始配置** 为裁剪后的输出层预留显存，避免槽位预算变化导致贪心解码路径切换。它改进了 Q4 候选词映射，让 Direct PLE 读取与 GPU 计算重叠，并对最多 127 行的小矩阵启用专用路径。完全命中同一缓存命名空间中的纯文本提示时，可恢复检查点保存的 logits。每次请求仍单独采样并生成回复。
- **Quant Mind** 使用同一发布程序和独立的草稿权重。正式解码比同期 v0.7 快 7.06%。在 12 项短输入任务中，中位数从 77.89 升至 80.32 tok/s，按总量计算的吞吐从 81.96 降至 81.21 tok/s。详见[独立复测](docs/BENCH_V080.md#independent-confirmation)。
- **Swift** 使用[单独的草稿权重](https://huggingface.co/quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent/tree/5dcb183664c91f07c2ceeab8190d1a47d80e19f3)，草稿上限为 7，步长成本为 0.18。在 12 项短输入任务中，解码中位数为 77.41 tok/s，同期 v0.7 为 77.82 tok/s。建议先用自己的输入验证。[查看 Swift 对照结果](docs/BENCH_V080.md#swift-draft-profile)。

<a id="rebuild-from-source"></a>
## 从源码构建

在仓库根目录执行 `bash scripts/prepare-seppia.sh seppia-src`，拉取[固定版本源码](https://github.com/laoguodong/seppia/commit/aee8a5e096a60905b04a8b45b424621ada2ba3cf) 并应用校验过的补丁。后续 ARM64 容器、编译器、CMake 参数、ABI 检查和打包步骤见[构建工作流](https://github.com/laoguodong/seppia-orin-sm87/blob/main/.github/workflows/build-orin.yml)。编译无需模型权重。

v0.8.0-orin2 使用[构建 51248576473](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51248576473) 中通过板端测试的可执行文件。发布包还包含中文文档、部署模板和七项测速脚本。

v0.8.0-orin1 的可执行文件来自[构建 51071259056](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51071259056)。发布时更新了版本信息、服务示例、文档和声明，可执行文件保持不变。

历史资料包括 [v0.7 发布包](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.7.0-orin3)、[v0.7 实测报告](https://github.com/laoguodong/seppia-orin-sm87/blob/main/docs/BENCH_V070.md) 和[移植记录](https://github.com/laoguodong/seppia-orin-sm87/blob/main/docs/PORT_NOTES.md)。
