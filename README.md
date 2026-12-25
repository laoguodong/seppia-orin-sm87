# Seppia v0.8.3 Orin SM87 中文使用指南

适用于 NVIDIA Orin（32 GB 统一内存实测），运行环境为 **Linux AArch64、SM 8.7、CUDA 12.2、Ubuntu 20.04 ABI（`GLIBC <= 2.31`）**。

这是经过修改的 Seppia，采用 **[Business Source License 1.1](LICENSE)**。用于生产环境前，请阅读许可条款和[第三方声明](THIRD_PARTY_NOTICES.txt)。安装包不含模型权重。

---

## 最新候选发布版：`v0.8.3-orin-rc1`（基于 `v0.8.3-orin25`）

`v0.8.3-orin-rc1` 基于上游 [`sfumato-ai/seppia@2db56b2d`](https://github.com/sfumato-ai/seppia/commit/2db56b2d330acfe5388029bdbba344bc5858c920) 与 Orin SM87 实测版本 `v0.8.3-orin25`（commit [`d09edccd`](https://github.com/laoguodong/seppia-orin-sm87/commit/d09edccd31bedab5ccd9c94b0ac9db608fe64b74)，补丁 SHA-256 `1be8a111f5aee0f37430eec6c2ac9ae88c2516558b3d039a65e7bdd2e2edf5b2`），在解码速度、输出层延迟与 256K 长上下文统一内存余量上均已全面反超线上 `v0.8.0-orin2`。

- **发布页**：[v0.8.3-orin-rc1 Release](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin-rc1)
- **CI 构建记录**：[构建 Run 51797802278](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51797802278) · [发布 Run 51799592233](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51799592233)
- **推荐启动参数**：
  ```sh
  --ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M
  ```

### 与线上 `v0.8.0-orin2` 板端实测对比

测试平台：32 GB NVIDIA Orin（`Swap=0`），主模型 Qwen4 35B A3B（IQ4_XS），草稿模型 Quant Mind DFlash2，上下文上限 `262144`，KV 量化 `seal4`，Direct-PLE 缓存 `512M`。

| 指标 | 线上 `v0.8.0-orin2` | **`v0.8.3-orin-rc1` (`orin25`)** | 变化 |
|---|---:|---:|---:|
| 5 场景平均解码速度（tok/s） | 106.02 | **107.20** | **+1.18 tok/s** |
| `r=1` 全模型前向耗时 `sum`（ms） | 20.730 | **20.274** | **-0.456 ms** |
| `r=1` 输出层 `head` 耗时（ms） | 1.574 | **1.452** | **-0.122 ms** |
| `m1_avg` 单步均耗时（ms） | — | **21.17** | `m=1` 三平面融合实测 **-0.190 ms/call** |
| `pruned_unembed` 误回退率 | — | **`fb=none`（0 回退）** | 消除 `post_close_ban` 触发 `dense_lm_head` |
| `POST_LONG` 剩余 `MemAvailable` | ~1.35 GiB | **2.145 GiB** | **约 +810 MiB**，`evict=0` |

> 同系列 `v0.8.3-orin24` 在相同测试集上录得：5 场景均速 `107.41 tok/s`、6 场景均速 `99.57 tok/s`（代码 `137.2` / 数学 `133.3` / Agent `132.0 tok/s`）；`v0.8.3-orin25` 在此基础上进一步引入 `m=1` 三平面融合，单步 `head` 再降 `0.190 ms/call`。

---

## `v0.8.3` 核心优化详解

相比 `v0.8.0-orin2`，`v0.8.3-orin-rc1` 在上游 v0.8.3 架构基础上针对 Orin 16-SM（SM87）与 32 GB 统一内存做了五类深度优化：

1. **输出层 `pruned_unembed` 零回退与 `m=1` 三平面融合（`orin22`–`orin25`）**
   - **恢复 `EmitProb=false` 快速路径**：对齐 SM87 贪心解码无概率输出路径。
   - **消除 `dense_lm_head` 误回退（`fb=none`）**：通过 `single_banned_token()` 快速路径直接处理 `ThinkingBudgetConstraint::Phase::post_close_ban`，避免此前 30%–67% 的调用回退到稠密 `dense_lm_head`。
   - **`m=1` 三平面融合流水线**：默认启用 `SEPPIA_ORIN_M1_PLANE012=1`，将 `m=1` 路由至 `pass1_plane012 + filter<3> + refine_plane3`，消除原 `m=1` 路径多余的 `refine_plane2` 扫描，板端实测稳定提速 **-0.190 ms/call**。
2. **MoE `IQ4_XS` 权重重排与线程束融合（`SEPPIA_ORIN_IQ4_UP=3`）**
   - 默认开启 `SEPPIA_ORIN_IQ4_UP=3`：同一线程束共享输入读取并用整数归约合并部分和，启动时在内存中自动重排 IQ4_XS 索引（不改写磁盘 GGUF 文件），主模型权重、每 token 8 个专家及浮点累加顺序保持不变。
   - 板端同轮单变量对照（`IQ4_UP=3` vs `0`）实锤均值快 **-0.33 ms/spec_rnd**（逐轮 `-0.38 ~ -0.51 ms`）。
   - 同时保留 `skip_fuse_wl=true`（`SEPPIA_S8TC_NO_FUSE_WL`），防止 Orin 16-SM 上因寄存器压力过高导致 occupancy 下降。
3. **DFlash2 投机解码自适应预算（SM87 默认调优）**
   - 内置 Orin 实测最优投机解码参数：`step_cost=0.080`、`c0=0.76`、`p0_min=0.48`、`cum_floor=0.38`、`ema_gate=1.80`、`q4_smem=on`、`ckpt_slots=4/28`，在保证输出质量的同时最大化有效接受长度。
4. **Direct-PLE 异步预热与 32 GB 统一内存保护**
   - 默认启用 `split_ple=true`、`warm_ple_anchor_cache_async` 以及 CUDA Graph 缓存上限 `step_graphs_.max_entries=12`。
   - 配合 `--ple-io direct --ple-cache 512M` 与 `--quant kv=seal4,vision=int4`，在 `Swap=0` 的 32 GB Orin 上将长上下文 `nvmap_used` 稳定控制在 `<= 26,110,000K`，`POST_LONG` 后仍保有 **`2.145 GiB`** 可用内存且 **`evict=0`**。
5. **零开销前向分层剖析（`SEPPIA_FWD_PROF=1`）**
   - 新增 16 桶前向耗时统计及 `head_prof` / `pruned_prof` 子段拆解（含 `fb=` 回退原因追踪），默认关闭零额外开销，便于板端定位各模块瓶颈。

---

## `v0.8.3-orin-rc1` 内置默认参数与常用环境变量

下列参数在 `v0.8.3-orin-rc1` 的 Orin SM87 环境下**已默认生效**，日常部署无需手动逐一配置；仅在做 A/B 对照或调试时按需覆盖：

| 环境变量 | SM87 默认值 | 说明 | 调试 / A/B 回退值 |
|---|---:|---|---|
| `SEPPIA_ORIN_M1_PLANE012` | `1` | 开启 `m=1` `pruned_unembed` 三平面融合（`pass1_plane012`） | `0`（回退 2-plane） |
| `SEPPIA_ORIN_IQ4_UP` | `3` | 开启 IQ4_XS MoE 线程束共享输入 + 整数归约优化 | `0`（关闭） |
| `SEPPIA_S8TC_NO_FUSE_WL` | 开启（`skip_fuse_wl=true`） | 避免 16-SM 上 s8tc 寄存器溢出降占用 | 设为 `0` 强制融合 |
| `SEPPIA_DFLASH2_STEP_COST` | `0.080` | DFlash2 投机步长成本系数 | 按草稿模型微调 |
| `SEPPIA_DFLASH2_C0_RATIO` | `0.76` | DFlash2 首步代价比例 | 按需覆盖 |
| `SEPPIA_DFLASH2_P0_MIN` | `0.48` | DFlash2 首步最小接受概率阈值 | 按需覆盖 |
| `SEPPIA_DFLASH2_CUM_FLOOR` | `0.38` | DFlash2 累积接受概率下限 | 按需覆盖 |
| `SEPPIA_DFLASH2_EMA_GATE` | `1.80` | DFlash2 EMA 门控阈值 | 按需覆盖 |
| `SEPPIA_DFLASH2_Q4_SMEM` | 开启（`on`） | DFlash2 Q4 共享内存加速路径 | `0`（关闭） |
| `SEPPIA_DFLASH2_CKPT_SLOTS` | `4/28` | DFlash2 检查点槽位配置 | 按内存预算覆盖 |
| `SEPPIA_GRAPH_CACHE_CAP` | `12` | `step_graphs_.max_entries` 上限，控制统一内存占用 | 建议 `<= 12` |
| `SEPPIA_FWD_PROF` | `0`（关闭） | 设为 `1` 输出 16 桶前向耗时与 `head_prof`/`pruned_prof` | `1`（仅压测诊断用） |

---

## 校验并运行 `v0.8.3-orin-rc1` 发布包

### 1. 下载与完整性校验

从 GitHub 下载 [v0.8.3-orin-rc1 发布包及校验文件](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin-rc1)，放在空目录中执行：

```sh
sha256sum -c seppia-orin-sm87-linux-aarch64.tar.gz.sha256
tar xzf seppia-orin-sm87-linux-aarch64.tar.gz
sha256sum -c SHA256SUMS.txt
./seppia-orin-sm87/bin/seppia --help
```

解压后可核对包内 `BASE_COMMIT.txt`：
- `version=v0.8.3-orin25`
- `commit=2db56b2d330acfe5388029bdbba344bc5858c920`
- `patch_sha256=1be8a111f5aee0f37430eec6c2ac9ae88c2516558b3d039a65e7bdd2e2edf5b2`

### 2. 配置服务与启动参数

1. 准备主模型（Qwen4 35B A3B IQ4_XS）及配套 [Quant Mind 草稿模型](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50)（校验值见 [docs/BENCH_V080.md](docs/BENCH_V080.md#quant-mind-uncensored-agent-profile)）。
2. 参考服务模板 [deploy/seppia-serve-quant-mind-iq4.service](deploy/seppia-serve-quant-mind-iq4.service)，按本机情况修改用户、工作目录、动态库、可执行文件及模型路径（模板默认仅监听 `127.0.0.1:8080`）。
3. 推荐启动参数保持：
   ```sh
   --ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M
   ```
   > `v0.8.3-orin-rc1` 已内置 `SEPPIA_ORIN_IQ4_UP=3` 与 `SEPPIA_ORIN_M1_PLANE012=1` 默认值，使用 `--ple-cache 512M` 可在 32 GB Orin（`Swap=0`）上维持 `2.1+ GiB` 长文可用内存。**切勿在同一台 32 GB Orin 上并发启动两个模型实例。**
4. 启动验收检查：
   - 日志包含 `pruned_unembed=ready` 与 `shortlist=prefix`；
   - 健康检查接口 `GET /health` 返回 `200 ok`；
   - 如开启 `SEPPIA_FWD_PROF=1` 验证，确认 `head_prof` 中 `fb=none`（零误回退）。

---

## 从源码构建

在仓库根目录执行以下命令，拉取固定上游基线 [`sfumato-ai/seppia@2db56b2d`](https://github.com/sfumato-ai/seppia/commit/2db56b2d330acfe5388029bdbba344bc5858c920) 并应用经 SHA-256 校验的 `patches/seppia-orin-sm87.patch`：

```sh
bash scripts/prepare-seppia.sh seppia-src
```

完整的 ARM64 容器（`nvidia/cuda:12.2.2-devel-ubuntu20.04`）、CMake 参数、`GLIBC <= 2.31` ABI 检查及打包流程见 [构建工作流](.github/workflows/build-orin.yml)。编译无需模型权重。

### 版本与构建追溯

| 发布标签 | 内部版本 | 上游基线 | CI 构建记录 | 说明 |
|---|---|---|---|---|
| **[v0.8.3-orin-rc1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin-rc1)** | `v0.8.3-orin25` | `2db56b2d` | [Run 51797802278](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51797802278) | **当前推荐**：零回退 `pruned_unembed` + `m=1` 三平面融合 + 2.145 GiB 长文余量 |
| [v0.8.0-orin2](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin2) | `v0.8.0-orin2` | `aee8a5e0` | [Run 51248576473](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51248576473) | 线上稳定基线，引入 IQ4_XS 权重重排与 `SEPPIA_ORIN_IQ4_UP=3` |
| [v0.8.0-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin1) | `v0.8.0-orin1` | `aee8a5e0` | [Run 51071259056](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51071259056) | v0.8 首个 Orin SM87 发布包 |
| [v0.7.0-orin3](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.7.0-orin3) | `v0.7.0-orin3` | v0.7 | — | 历史版本，见 [v0.7 实测报告](docs/BENCH_V070.md) 与 [移植记录](docs/PORT_NOTES.md) |

---

## 历史基线参考（`v0.8.0` 实测数据）

以下章节保留 `v0.8.0` 阶段的完整对照数据，便于纵向追踪从 `v0.7` 到 `v0.8.0` 再到 `v0.8.3-orin-rc1` 的性能演进。详细输入、基准值与质量分数见 [docs/BENCH_V080.md](docs/BENCH_V080.md)。

### `v0.8.0` 配置对比

在 32 GB Orin 上，**IQ4_XS 权重重排 + Quant Mind** 使用同一套 Qwen4 35B A3B 主模型，合并 24 次单请求解码后中位数为 **79.84 tok/s**，比上版 IQ4_XS 优化高 2.68%，比同期 v0.7 高 11.69%。

| 运行配置 | 所需程序 | 解码中位数（tok/s） | 热请求耗时中位数（ms） |
|---|---|---:|---:|
| [IQ4_XS 权重重排 + Quant Mind](deploy/seppia-serve-quant-mind-iq4.service) | v0.8.0-orin2 | **79.84** | **359.13** |
| [上版 IQ4_XS + Quant Mind](https://github.com/laoguodong/seppia-orin-sm87/tree/d336594c3ecf8a777ef732913212edf458791436) | d336594 | 77.76 | 368.94 |
| [Quant Mind](deploy/seppia-serve-quant-mind.service) | v0.8.0-orin1 | 76.50 | 374.33 |
| [Swift](deploy/seppia-serve-swift.service) | v0.8.0-orin1 | 74.57 | 393.00 |
| [原始配置](deploy/seppia-serve.service) | v0.8.0-orin1 | 72.67 | 406.12 |

### `v0.8.0` 七场景实测（tok/s）

| 测试场景（输出上限） | v0.7 原配置 | v0.8 orin1 + QM | v0.8 orin2 优化版 + QM | 优化版较 v0.7 | 优化版较 orin1 |
|---|---:|---:|---:|---:|---:|
| 中文冷启动（256） | 66.10 | 69.88 | 72.52 | +9.7% | +3.8% |
| 中文热请求（256） | 74.45 | 73.42 | 76.51 | +2.8% | +4.2% |
| 代码生成（256） | 119.85 | 115.05 | 121.60 | +1.5% | +5.7% |
| Agent 思考（384） | 133.73 | 133.14 | 141.70 | +6.0% | +6.4% |
| 数学推理（384） | 128.46 | 130.51 | 138.05 | +7.5% | +5.8% |
| 4K 预填充 / 解码（128） | 2,052.2 / 50.12 | 2,171.1 / 53.14 | 2,212.4 / 54.72 | +9.2% | +3.0% |
| 视觉问答（128） | 120.89（0.210 秒，3/3） | 148.50（0.217 秒，3/3） | 156.87（0.210 秒，3/3） | +29.8% | +5.6% |

> QM 为 Quant Mind 草稿模型。4K 一行依次列出预填充和解码速度，视觉括号内为首 token 延迟和答对次数；百分比按解码速度计算。已知限制与每轮明细见 [docs/BENCH_V080.md#seven-scenarios](docs/BENCH_V080.md#seven-scenarios)。
>
> 历史配置说明（`v0.8.0-orin1`）：
> - **原始配置**：为裁剪后的输出层预留显存，改进 Q4 候选词映射，支持 Direct PLE 读取与 GPU 计算重叠，对最多 127 行的小矩阵启用专用路径，并支持完全命中同命名空间纯文本提示时恢复检查点 logits。
> - **Quant Mind**：使用独立草稿权重，正式解码比同期 v0.7 快 7.06%（详见 [独立复测](docs/BENCH_V080.md#independent-confirmation)）。
> - **Swift**：使用 [Swift 草稿权重](https://huggingface.co/quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent/tree/5dcb183664c91f07c2ceeab8190d1a47d80e19f3)，草稿上限 7，步长成本 0.18（详见 [Swift 对照结果](docs/BENCH_V080.md#swift-draft-profile)）。
