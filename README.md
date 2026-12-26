# Seppia v0.8.3 Orin SM87 中文使用指南

适用于 NVIDIA Orin（32 GB 统一内存实测），运行环境为 **Linux AArch64、SM 8.7、CUDA 12.2、Ubuntu 20.04 ABI（`GLIBC <= 2.31`）**。

这是经过修改的 Seppia，采用 **[Business Source License 1.1](LICENSE)**。用于生产环境前，请阅读许可条款和[第三方声明](THIRD_PARTY_NOTICES.txt)。安装包不含模型权重。

---

## 最新正式发布版：`v0.8.3-orin1`（基于 `v0.8.3-orin29`）

`v0.8.3-orin1` 基于上游 [`sfumato-ai/seppia@2db56b2d`](https://github.com/sfumato-ai/seppia/commit/2db56b2d330acfe5388029bdbba344bc5858c920) 与 Orin SM87 实测版本 `v0.8.3-orin29`（commit [`b4b309d9`](https://github.com/laoguodong/seppia-orin-sm87/commit/b4b309d952498b103556fd31032e0240f24801f8)，补丁 SHA-256 `fd22996f7c75515dd5993b9887ec7a59f4d3d60af2c3a38e4b9804724381ddd7`）。相比候选版 `v0.8.3-orin-rc1`（`orin25`）与上一代线上基线 `v0.8.0-orin2`，正式版在综合解码速度、中文/双语多场景吞吐与 256K 长上下文统一内存余量上均达到新高。

- **发布页**：[v0.8.3-orin1 Release](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin1)
- **CI 构建记录**：[构建 Run 51870366510](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51870366510)
- **推荐启动参数**：
  ```sh
  --ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M
  ```

### 板端实测对比（`v0.8.3-orin1` vs `v0.8.3-orin-rc1` vs `v0.8.0-orin2`）

测试平台：32 GB NVIDIA Orin（`Swap=0`），主模型 Qwen4 35B A3B（IQ4_XS），草稿模型 Quant Mind DFlash2，上下文上限 `262144`，KV 量化 `seal4`，Direct-PLE 缓存 `512M`。

| 指标 | `v0.8.0-orin2` | `v0.8.3-orin-rc1` (`orin25`) | **`v0.8.3-orin1` (`orin29`)** |
|---|---:|---:|---:|
| Core 5 场景均速（tok/s） | 106.02 | 107.20 | **107.65** |
| Core 6 场景均速（含 `LONG_2048`，tok/s） | — | 99.25 | **99.79** |
| 5 题多场景均速（`ZH_WARM/TECH/PROSE/EN_MIX/LONG_512`） | — | 76.78（`seg0`） | **79.30**（**+2.52 tok/s**，`draft 2.65ms`） |
| `AGENT_JSON` 裸 JSON（`raw_valid=True`，tok/s） | — | 131.6 | **135.5** |
| `VISION_QA` #1 / #2 / #3（tok/s） | — | 145.0 / 166.3 / 166.5（0.108s） | **145.7 / 168.8 / 168.9**（**0.107s**） |
| `LONG_2048`（`t=0.3`，tok/s） | — | 59.5 | **60.5**（`acc 1.18`） |
| `r=1` 前向耗时 `sum` / `head`（ms） | 20.730 / 1.574 | 20.274 / 1.452 | **20.292 / 1.488**（`pruned_prof=1.434ms`） |
| `pruned_unembed` 全行宽 `r=1..8` 回退 | — | `fb=none`（0 回退） | **`fb=none`（0 回退）** |
| `POST_LONG nvmap_used`（红线 `<= 26.11M K`） | — | 25,978,508K | **25,963,464K** |
| `POST_LONG MemAvailable`（红线 `>= 2.1 GiB`） | ~1.35 GiB | 2.145 GiB（2,196 MiB） | **2.178 GiB（2,230 MiB，+34 MiB）**，`evict=0` |

> 同机实测明细（`v0.8.3-orin1` 默认 `seg3 + HYST=0`）：`ZH_WARM 75.1`（`27.38ms`）、`CODE_WARM 135.5`、`AGENT_JSON 135.5`、`MATH_WARM 132.9`、`PREFILL_4K 2142.0 / 59.2`、`VISION_QA 145.7 / 168.8 / 168.9`、`LONG_2048 60.5`。

---

## `v0.8.3` 核心优化详解

相比 `v0.8.0-orin2`，`v0.8.3-orin1` 在上游 v0.8.3 架构基础上针对 Orin 16-SM（SM87）与 32 GB 统一内存做了六类深度优化：

1. **Qwen4 248K CJK 分段词表 Shortlist（`orin26`–`orin29`）**
   - 默认启用 `SEPPIA_DFLASH2_SEGMENTS=3`（`seg3: 32768/119200/248320, q4=118688`）与 `SEPPIA_DFLASH2_SEG_HYST=0`。
   - 将 Qwen4 248K 词表中的英文前缀与高频 CJK 区间紧凑重排至 `q4=118688` 的 Q4 词表（相较传统 `prefix` 模式 `q4=196096` 减少约 39% 词表显存与访存带宽），并通过 CPU 单元测试完整验证 `mode=0..4` 无重叠、无越界与热区对齐。
   - 板端 5 题多场景（`ZH_WARM / ZH_TECH / ZH_PROSE / ZH_EN_MIX / ZH_LONG_512`）实测均速 **`79.30 tok/s`**（相对 `seg0` 提升 **`+2.52 tok/s`**），同时 `POST_LONG MemAvailable` 再多出 **`+34 MiB`**（`2.178 GiB`）。
   - 同时内置可选档位 `SEPPIA_DFLASH2_SEGMENTS=4`（`32768/149376/248320, q4=148864`，覆盖 `GAP1` 区间，适合极高比例生僻混合词场景）与 `SEPPIA_DFLASH2_SEGMENTS=0`（回退 `prefix` 模式），并支持 `SEPPIA_DRAFT_TRACE=1` 输出 `[dflash2_shortlist]` 切档与 `miss_tok` 区域诊断。
2. **输出层 `pruned_unembed` 零回退与 `m=1` 三平面融合（`orin22`–`orin25`）**
   - **恢复 `EmitProb=false` 快速路径**：对齐 SM87 贪心解码无概率输出路径。
   - **消除 `dense_lm_head` 误回退（`fb=none`）**：通过 `single_banned_token()` 快速路径直接处理 `ThinkingBudgetConstraint::Phase::post_close_ban`，避免此前 30%–67% 的调用回退到稠密 `dense_lm_head`。
   - **`m=1` 三平面融合流水线**：默认启用 `SEPPIA_ORIN_M1_PLANE012=1`，将 `m=1` 路由至 `pass1_plane012 + filter<3> + refine_plane3`，消除原 `m=1` 路径多余的 `refine_plane2` 扫描，板端实测稳定提速 **-0.190 ms/call**。
3. **MoE `IQ4_XS` 权重重排与线程束融合（`SEPPIA_ORIN_IQ4_UP=3`）**
   - 默认开启 `SEPPIA_ORIN_IQ4_UP=3`：同一线程束共享输入读取并用整数归约合并部分和，启动时在内存中自动重排 IQ4_XS 索引（不改写磁盘 GGUF 文件），主模型权重、每 token 8 个专家及浮点累加顺序保持不变。
   - 板端同轮单变量对照（`IQ4_UP=3` vs `0`）实锤均值快 **-0.33 ms/spec_rnd**（逐轮 `-0.38 ~ -0.51 ms`）。
   - 同时保留 `skip_fuse_wl=true`（`SEPPIA_S8TC_NO_FUSE_WL`），防止 Orin 16-SM 上因寄存器压力过高导致 occupancy 下降。
4. **DFlash2 投机解码自适应预算（SM87 默认调优）**
   - 内置 Orin 实测最优投机解码参数：`step_cost=0.080`、`c0=0.76`、`p0_min=0.48`、`cum_floor=0.38`、`ema_gate=1.80`、`q4_smem=on`、`ckpt_slots=4/29`，在保证输出质量的同时最大化有效接受长度。
5. **Direct-PLE 批量 `io_uring`、异步预热与 32 GB 统一内存保护**
   - 默认启用 `SEPPIA_DIRECT_IO_BATCH=128`（Direct-PLE `io_uring` 批量提交）、`split_ple=true`、`warm_ple_anchor_cache_async` 以及 CUDA Graph 缓存上限 `step_graphs_.max_entries=12`。
   - 配合 `--ple-io direct --ple-cache 512M` 与 `--quant kv=seal4,vision=int4`，在 `Swap=0` 的 32 GB Orin 上将长上下文 `nvmap_used` 稳定控制在 `25,963,464K`（`<= 26,110,000K`），`POST_LONG` 后仍保有 **`2.178 GiB`** 可用内存且 **`evict=0`**（`draft_ws=25.12 MiB`、`heap=340.3 MiB`）。
6. **零开销前向分层剖析与草稿诊断（`SEPPIA_FWD_PROF=1` / `SEPPIA_DRAFT_TRACE=1`）**
   - 新增 16 桶前向耗时统计及 `head_prof` / `pruned_prof` 子段拆解（含 `fb=` 回退原因追踪），以及 `SEPPIA_DRAFT_TRACE=1` 下的 `[dflash2_shortlist]` 切档日志，默认关闭零额外开销。

---

## `v0.8.3-orin1` 内置默认参数与常用环境变量

下列参数在 `v0.8.3-orin1` 的 Orin SM87 环境下**已默认生效**，日常部署无需手动逐一配置；仅在做 A/B 对照或调试时按需覆盖：

| 环境变量 | SM87 默认值 | 说明 | 调试 / A/B 回退值 |
|---|---:|---|---|
| `SEPPIA_DFLASH2_SEGMENTS` | `3` | Qwen4 248K CJK 分段词表（`seg3: 32768/119200/248320, q4=118688`） | `0`（回退 `prefix`）、`4`（覆盖 `GAP1`，`q4=148864`） |
| `SEPPIA_DFLASH2_SEG_HYST` | `0` | 分段词表切档滞回模式（`0` 无滞回延迟，实测最优） | `1`（滞回防抖）、`2`（仅限步降级） |
| `SEPPIA_DIRECT_IO_BATCH` | `128` | Direct-PLE `io_uring` 批量提交上限 | `64`（保守批量） |
| `SEPPIA_ORIN_M1_PLANE012` | `1` | 开启 `m=1` `pruned_unembed` 三平面融合（`pass1_plane012`） | `0`（回退 2-plane） |
| `SEPPIA_ORIN_IQ4_UP` | `3` | 开启 IQ4_XS MoE 线程束共享输入 + 整数归约优化 | `0`（关闭） |
| `SEPPIA_S8TC_NO_FUSE_WL` | 开启（`skip_fuse_wl=true`） | 避免 16-SM 上 s8tc 寄存器溢出降占用 | 设为 `0` 强制融合 |
| `SEPPIA_DFLASH2_STEP_COST` | `0.080` | DFlash2 投机步长成本系数 | 按草稿模型微调 |
| `SEPPIA_DFLASH2_C0_RATIO` | `0.76` | DFlash2 首步代价比例 | 按需覆盖 |
| `SEPPIA_DFLASH2_P0_MIN` | `0.48` | DFlash2 首步最小接受概率阈值 | 按需覆盖 |
| `SEPPIA_DFLASH2_CUM_FLOOR` | `0.38` | DFlash2 累积接受概率下限 | 按需覆盖 |
| `SEPPIA_DFLASH2_EMA_GATE` | `1.80` | DFlash2 EMA 门控阈值 | 按需覆盖 |
| `SEPPIA_DFLASH2_Q4_SMEM` | 开启（`on`） | DFlash2 Q4 共享内存加速路径 | `0`（关闭） |
| `SEPPIA_DFLASH2_CKPT_SLOTS` | `4/29` | DFlash2 检查点槽位配置 | 按内存预算覆盖 |
| `SEPPIA_GRAPH_CACHE_CAP` | `12` | `step_graphs_.max_entries` 上限，控制统一内存占用 | 建议 `<= 12` |
| `SEPPIA_FWD_PROF` | `0`（关闭） | 设为 `1` 输出 16 桶前向耗时与 `head_prof`/`pruned_prof` | `1`（仅压测诊断用） |
| `SEPPIA_DRAFT_TRACE` | `0`（关闭） | 设为 `1` 输出 `[dflash2_shortlist]` 切档与 `miss_tok` 诊断 | `1`（仅压测诊断用） |

---

## 校验并运行 `v0.8.3-orin1` 发布包

### 1. 下载与完整性校验

从 GitHub 下载 [v0.8.3-orin1 发布包及校验文件](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin1)，放在空目录中执行：

```sh
sha256sum -c seppia-orin-sm87-linux-aarch64.tar.gz.sha256
tar xzf seppia-orin-sm87-linux-aarch64.tar.gz
sha256sum -c SHA256SUMS.txt
./seppia-orin-sm87/bin/seppia --help
```

解压后可核对包内 `BASE_COMMIT.txt`：
- `version=v0.8.3-orin29`
- `commit=2db56b2d330acfe5388029bdbba344bc5858c920`
- `patch_sha256=fd22996f7c75515dd5993b9887ec7a59f4d3d60af2c3a38e4b9804724381ddd7`

### 2. 配置服务与启动参数

1. 准备主模型（Qwen4 35B A3B IQ4_XS）及配套 [Quant Mind 草稿模型](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50)（校验值见 [docs/BENCH_V080.md](docs/BENCH_V080.md#quant-mind-uncensored-agent-profile)）。
2. 参考服务模板 [deploy/seppia-serve-quant-mind-iq4.service](deploy/seppia-serve-quant-mind-iq4.service)，按本机情况修改用户、工作目录、动态库、可执行文件及模型路径（模板默认仅监听 `127.0.0.1:8080`）。
3. 推荐启动参数保持：
   ```sh
   --ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M
   ```
   > `v0.8.3-orin1` 已内置 `SEPPIA_DFLASH2_SEGMENTS=3`、`SEPPIA_DFLASH2_SEG_HYST=0`、`SEPPIA_DIRECT_IO_BATCH=128`、`SEPPIA_ORIN_IQ4_UP=3` 与 `SEPPIA_ORIN_M1_PLANE012=1` 默认值，使用 `--ple-cache 512M` 可在 32 GB Orin（`Swap=0`）上维持 `2.17+ GiB` 长文可用内存。**切勿在同一台 32 GB Orin 上并发启动两个模型实例。**
4. 启动验收检查：
   - 日志包含 `shortlist=seg3(32768/119200/248320, q4=118688)` 与 `pruned_unembed=on`；
   - 健康检查接口 `GET /health` 返回 `200 ok`；
   - 如开启 `SEPPIA_FWD_PROF=1` 验证，确认 `head_prof` 全行宽 `r=1..8` 均为 `fb=none`（零误回退）。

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
| **[v0.8.3-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin1)** | `v0.8.3-orin29` | `2db56b2d` | [Run 51870366510](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51870366510) | **当前正式推荐**：Qwen4 CJK 分段词表 `seg3` + Direct-PLE `batch=128` + 零回退 `m=1` 三平面融合 + 2.178 GiB 长文余量 |
| [v0.8.3-orin-rc1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin-rc1) | `v0.8.3-orin25` | `2db56b2d` | [Run 51797802278](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51797802278) | v0.8.3 首个候选版：零回退 `pruned_unembed` + `m=1` 三平面融合 + 2.145 GiB 长文余量 |
| [v0.8.0-orin2](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin2) | `v0.8.0-orin2` | `aee8a5e0` | [Run 51248576473](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51248576473) | 上代线上稳定基线，引入 IQ4_XS 权重重排与 `SEPPIA_ORIN_IQ4_UP=3` |
| [v0.8.0-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin1) | `v0.8.0-orin1` | `aee8a5e0` | [Run 51071259056](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51071259056) | v0.8 首个 Orin SM87 发布包 |
| [v0.7.0-orin3](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.7.0-orin3) | `v0.7.0-orin3` | v0.7 | — | 历史版本，见 [v0.7 实测报告](docs/BENCH_V070.md) 与 [移植记录](docs/PORT_NOTES.md) |

---

## 历史基线参考（`v0.8.0` 实测数据）

以下章节保留 `v0.8.0` 阶段的完整对照数据，便于纵向追踪从 `v0.7` 到 `v0.8.0` 再到 `v0.8.3-orin1` 的性能演进。详细输入、基准值与质量分数见 [docs/BENCH_V080.md](docs/BENCH_V080.md)。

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
