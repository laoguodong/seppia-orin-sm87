# Seppia v0.8.3 Orin SM87 中文使用指南

适用于 NVIDIA Orin（32 GB 统一内存实测），运行环境为 **Linux AArch64、SM 8.7、CUDA 12.2、Ubuntu 20.04 ABI（`GLIBC <= 2.31`）**。

这是经过修改的 Seppia，采用 **[Business Source License 1.1](LICENSE)**。用于生产环境前，请阅读许可条款和[第三方声明](THIRD_PARTY_NOTICES.txt)。安装包不含模型权重。

---

## `v0.8.3-orin33` 消融结论与回退归档（晋级 `v0.8.3-orin32` 为 `v0.8.3-orin3` 正式基线）

`v0.8.3-orin33`（Commit `c3c5c7a9` / CI Run `51904959122`）的两项 SM87 算子实验经 Orin 32 GB 三臂消融（`A 0/0`、`B 1/0`、`C 1/1`）实测，**已彻底回退至 6/6 红线全 PASS 的 `v0.8.3-orin32`（`patch_sha256=990a51aede5bb8531865f76d2fc88d2f601d7190751df15ea7c68eb1145827b2`）**：

1. **`SEPPIA_ORIN_Q8_S8TC_2STAGE`（已移除）**：三臂 5/5 `exact_eq=True` 严格无损，但在 Orin SM87 16 SMs 下 2-stage 预取增加寄存器压力，导致 `FWD_PROF` 全行宽负优化（`r=3..8 +0.035~0.063ms`）、Core 5 `-0.21`、`CODE_EDIT -1.0 tok/s`。
2. **`SEPPIA_ORIN_GDN_LINEAR_FAST`（已移除）**：
   - GDN `128_g16_kernel` 在 `prev_n` deferred fold 前即调用 `init_conv_hist_solo`（拉长 `h0/h1/h2` 寄存器活跃期）并多一层 `base` 分块循环，Orin SM87 上反而比 `128_tree_kernel` 慢 `+0.025~0.140ms`（`r=8 +0.069ms`）。
   - QSA `tree_attn_mask=nullptr` 触发 `gqa_decode_tc_dense_m_kernel`（`splits=16` + `gqa_reduce_splits_kernel` + FP16 反量化）替代 `gqa_decode_tc_coop_kernel`（`splits=2` + 融合 `cptc` MMA）；虽在 `CODE_EDIT`（`pos=640..1200`）因 4× KV 带宽复用提速 `-0.99ms/r`，但 `splits=16` 归约序与 FP16 路径差异在 4/5 确定性题（`t=0, seed=42`）引发贪心分叉，破坏红线 #6（`AGENT_JSON` 退化为 `` ```json `` 围栏、`CODE_WARM` 接受率 `3.62→2.74`、Core 5 `110.61→104.93`），并因懒加载额外 kernel 增加 `+6 MiB nvmap`。

---

## 已通过全量板端验收：`v0.8.3-orin3` 正式基线（`v0.8.3-orin32` 5 阶段全绿归档）

`v0.8.3-orin32`（Commit [`f169a6ea`](https://github.com/laoguodong/seppia-orin-sm87/commit/f169a6ea47ef63e50b1c6796fda25ddb3d6ed48c)、[CI Run 51890296917](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51890296917)、Artifact `17889890802`、`bin/seppia` SHA-256 `928045c8df04740d9a7d9d991eebdae0d422f2a4024a7ad362d9b4c384ed851a`、`MAX_GLIBC=2.30`）在 Orin 32 GB 实机 5 阶段验收中 **6 项硬性红线全部 PASS**，累计合入 `orin30`（PR #623 SealKV）+ `orin31`（Direct-PLE 2-segment SLRU & `BATCH=128`）+ `orin32`（PLE 早提交重叠、Suffix 严格门槛、全链路 `/v1/stats` & `/metrics` 可观测性），作为 **`v0.8.3-orin3` 正式版发布基线** 归档：

- **6 项硬红线全 PASS**：`POST_LONG nvmap_used = 25,963,464K`（`<= 26,110,000K`）、`MemAvailable = 2,218 MiB (2.166 GiB)`（`>= 2.1 GiB`）、`evict/recapture/thrash = 0`、`head_prof` 全行宽 `r=1..8` 均为 `path=pruned_argmax fb=none`、`AGENT_JSON raw_valid=True, fenced=False, has_think=False`、PR #623 640t 连续 2 次 `exact_eq=True, garble=False`。
- **默认全开实测（`--ple-cache 512M`）**：Core 5 **`107.71`**、Core 6 **`100.06`**、5 题暖态均值 **`80.26`**（历史新高）；`ZH_COLD 71.8`、`ZH_WARM 75.1`、`CODE_WARM 136.5`、`AGENT_JSON 135.8 (3.66)`、`MATH_WARM 133.5`、`PREFILL_4K 2133.9 / 57.7`、`VISION_QA 148.5(0.121s) / 168.7 / 168.8(0.107s)`、`LONG_2048 61.8 (t=0.3)`、`CODE_EDIT 206.8 (6.68, 2.703s)`。
- **阶段 5A SLRU 真驱逐压测（`--ple-cache 64M / 479,344 slots`，`evictions=105,384 / 100,788`）**：`SLRU=1` vs `SLRU=0` → `hit_rate` **`68.90%` vs `59.57%`（`+9.33 pct`）**、`misses` `16,284` vs `21,174`（**`-23.1%`**）、`disk_reads / bytes_read` `16,235 / 65.45 MiB` vs `21,119 / 85.07 MiB`（**`-23.1%`**）、`ple_wait_ms_total` **`863.08ms` vs `1,023.06ms`（`-15.6%`**），5 题回探 `75.78` vs `75.50`（5/5 全胜）。
- **分开关最终定型**：
  - 保留默认开启：`SEPPIA_PLE_CACHE_SLRU=1`、`SEPPIA_DIRECT_IO_BATCH=128`、`SEPPIA_PLE_EARLY_SUBMIT=1`（`ZH_COLD ple_wait -5.9%`、`LONG_2048 -2.2%`）、`SEPPIA_DFLASH2_SUFFIX=1`、`SEPPIA_DFLASH2_SUFFIX_STRICT=1`（`AGENT_JSON +2.6 tok/s`，`CODE_EDIT 206.8` 无损）。
  - 维持默认关闭/中性：`SEPPIA_ORIN_S8TC_L2_EVICT=-1`（Orin 小 L2 下 `1` vs `0` 差值 `<= 0.02ms`）、`SEPPIA_WIDE_SUFFIX_SINGLE_BAN=0`（`CODE_EDIT` 仅变 `N/A` 无增益）、`SEPPIA_DFLASH2_TREE=0`、`--ple-cache 512M`、`--quant vision=int4`。

#### `v0.8.3-orin32` 完整 `r=1..8` 前向拆解（`SEPPIA_FWD_PROF=1`，单位 `ms`）

| `rows` | `hc_attn` | `gdn_proj` | `gdn_rec` | `gdn_out` | `qsa_proj` | `qsa_attn` | `qsa_out` | `hc_mlp` | `moe_router` | `moe_s8tc` | `head` | `sum` |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `r=1` | 1.631 | 3.615 | 1.191 | 2.062 | 1.352 | 0.364 | 0.727 | 1.617 | 1.074 | 4.511 | 1.474 | **20.330** |
| `r=3` | 1.819 | 3.712 | 2.019 | 2.085 | 1.390 | 0.476 | 0.735 | 1.781 | 1.037 | 8.805 | 1.741 | **26.416** |
| `r=4` | 1.825 | 3.719 | 2.304 | 2.089 | 1.392 | 0.512 | 0.735 | 1.788 | 1.029 | 10.475 | 1.704 | **28.424** |
| `r=6` | 1.841 | 3.747 | 2.895 | 2.101 | 1.414 | 0.670 | 0.756 | 1.806 | 0.984 | 13.485 | 2.011 | **32.659** |
| `r=8` | 1.856 | 3.851 | 3.483 | 2.102 | 1.418 | 0.834 | 0.762 | 1.828 | 0.941 | 16.056 | 2.092 | **36.279** |

---

## 最新正式发布版：`v0.8.3-orin2`（基于 `v0.8.3-orin30`）

`v0.8.3-orin2` 基于上游 [`sfumato-ai/seppia@2db56b2d`](https://github.com/sfumato-ai/seppia/commit/2db56b2d330acfe5388029bdbba344bc5858c920) 与 Orin SM87 实测版本 `v0.8.3-orin30`（commit [`53250120`](https://github.com/laoguodong/seppia-orin-sm87/commit/53250120aa8cd5207eeee002328cd96a0f982502)，补丁 SHA-256 `7e3a25d8245771e00c823bbc958d2a2722ef7684546e99858be69b3f9e02a923`）。在 `v0.8.3-orin1`（`orin29`）全部性能与内存红线保持零回退的基础上，定向合入了上游 **[PR #623](https://github.com/sfumato-ai/seppia/pull/623)（SealKV 32-token 未 seal 显存漏洞修复）**，彻底消除 `--quant kv=seal4` + DFlash2 宽验证 / 并发切回 solo 在跨越 368-token 边界时的长输出损坏与确定性漂移风险。

- **发布页**：[v0.8.3-orin2 Release](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin2)
- **CI 构建记录**：[构建 Run 51875272460](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51875272460)
- **关键校验值（SHA-256）**：
  - `seppia-orin-sm87-linux-aarch64.tar.gz`：`a93f71d3d2a4c504bb1c3f1f4bde167ff38adb46b01ddf7741eea4d01adca999`
  - `seppia-orin-sm87/bin/seppia`：`c31d0fad33c590a34a1cfa60ec29a3b1fde87adec71a62a2613001733b73f757`
- **推荐启动参数**：
  ```sh
  --ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M
  ```

### 板端实测对比（`v0.8.3-orin2` vs `v0.8.3-orin1` vs `v0.8.3-orin-rc1` vs `v0.8.0-orin2`）

测试平台：32 GB NVIDIA Orin（`Swap=0`，`MAX_GLIBC=2.30 <= 2.31`），主模型 Qwen4 35B A3B（IQ4_XS），草稿模型 Quant Mind DFlash2，上下文上限 `262144`，KV 量化 `seal4`，Direct-PLE 缓存 `512M`。

| 指标 | `v0.8.0-orin2` | `v0.8.3-orin-rc1` (`orin25`) | `v0.8.3-orin1` (`orin29`) | **`v0.8.3-orin2` (`orin30`)** |
|---|---:|---:|---:|---:|
| Core 5 场景均速（tok/s） | 106.02 | 107.20 | 107.65 | **107.66** |
| Core 6 场景均速（含 `LONG_2048`，tok/s） | — | 99.25 | 99.79 | **99.39** |
| 5 题多场景均速（`ZH_WARM/TECH/PROSE/EN_MIX/LONG_512`） | — | 76.78（`seg0`） | 79.30（`draft 2.65ms`） | **80.02**（无 profile）/ **79.24**（`draft 2.65ms`） |
| `AGENT_JSON` 裸 JSON（`raw_valid=True`，tok/s） | — | 131.6 | 135.5 | **135.5**（345t，`fenced=False`） |
| `VISION_QA` #1 / #2 / #3（tok/s） | — | 145.0 / 166.3 / 166.5 | 145.7 / 168.8 / 168.9 | **145.9 / 168.8 / 169.0**（0.123/0.107s） |
| `r=1` 前向耗时 `sum` / `head`（ms） | 20.730 / 1.574 | 20.274 / 1.452 | 20.292 / 1.488 | **20.306 / 1.486**（`pruned_prof=1.432ms`） |
| `pruned_unembed` 全行宽 `r=1..8` 回退 | — | `fb=none`（0 回退） | `fb=none`（0 回退） | **`fb=none`（0 回退）** |
| `POST_LONG nvmap_used`（红线 `<= 26.11M K`） | — | 25,978,508K | 25,963,464K | **25,963,464K** |
| `POST_LONG MemAvailable`（红线 `>= 2.1 GiB`） | ~1.35 GiB | 2.145 GiB（2,196 MiB） | 2.178 GiB（2,230 MiB） | **2.167 GiB（2,219 MiB）**，`evict=0` |

> 同机实测明细（`v0.8.3-orin2` 默认 `seg3 + HYST=0`）：`ZH_WARM 75.1`、`CODE_WARM 135.5`、`AGENT_JSON 135.5`、`MATH_WARM 132.9`、`PREFILL_4K 2141.8 / 59.2`、`VISION_QA 145.9 / 168.8 / 169.0`、`LONG_2048 58.0`（`35.96ms/rnd`）。
> PR #623 专项长代码验证（`temp=0, seed=42, max_tokens=640`，跨 368-token 边界）：Solo 连续 2 次输出逐字节完全一致（`122.0 / 127.3 tok/s`，`sha=6fec8c4277507766`，`exact_eq=True`，`garble=[]`）；并发 `Batch=2 → Solo` 切回探测 `640` tokens（`125.2 tok/s`，`accept=4.12/rnd`，`garble=[]`）零乱码、零崩溃。

### 消融实验归档：Tree-DFlash2（`SEPPIA_DFLASH2_TREE=1` vs `0`）

`v0.8.3-orin2` 已完整支持 `--ple-io direct` 下的树状验证（`Tree-DFlash2`，Quant Mind DFlash2 含完整 `candidate_selector` 码本，`selector_rank=256`、`selector_top_k=16`）。但在 Orin 16-SM / 205 GB/s 同二进制（SHA-256 `c31d0fad...`）1-to-1 A/B 实测中，**开启 `SEPPIA_DFLASH2_TREE=1` 全面劣化，必须保持默认 `SEPPIA_DFLASH2_TREE=0`**：

| 场景 / 指标 | **`TREE=0`（默认线性）** | `TREE=1`（`Tree-DFlash2`） | 差值 |
|---|---:|---:|---|
| Core 5 场景均速（tok/s） | **107.66** | 97.11 | **-10.55（-9.8%）** |
| Core 6 场景均速（含 `LONG_2048`，tok/s） | **99.39** | 90.75 | **-8.64（-8.7%）** |
| 5 题多场景均速（`ZH_WARM/TECH/PROSE/EN_MIX/LONG_512`） | **80.02** | 76.71 | **-3.31（-4.1%）** |
| `ZH_COLD` / `ZH_WARM`（256） | 71.6 / 75.1（`acc 1.03`） | 68.0 / 76.0（`acc 1.40`） | `+4.58 ~ +6.98 ms/rnd` |
| `CODE_WARM`（256） | **135.5**（`acc 3.62`） | 116.5（`acc 3.31`） | **-19.0**（`acc -0.31`） |
| `AGENT_JSON` | **135.5**（345t 裸 JSON） | 118.8（350t `fenced=True`） | **-16.7**（格式退化） |
| `MATH_WARM`（384） | **132.9**（`acc 3.77`） | 124.3（`acc 3.55`） | **-8.6**（`acc -0.22`） |
| `PREFILL_4K`（decode） | **59.2**（`34.48ms/rnd`） | 50.1（`45.90ms/rnd`） | **-9.1**（`+11.42ms/rnd`） |
| `LONG_2048`（`t=0.3`） | 58.0（`35.96ms/rnd`） | 59.0（`40.79ms/rnd`） | `+1.0`（`+4.83ms/rnd`） |
| `POST_LONG nvmap_used` / `MemAvailable` | **25,963,464K / 2.167 GiB** | 26,102,792K / **1.979 GiB** | **+136.1 MiB / 跌破 `2.1 GiB` 红线** |

> 结论：在 Orin 16-SM 上，树状验证的接受长度增益（`+0.24 ~ +0.37`）远不足以抵消单轮验证耗时暴涨（`+4.2 ~ +11.4 ms/rnd`），在高接受率代码/数学/JSON 上反而降低有效接受长度，且 `mega_graph` 额外捕获导致统一内存跌破 `2.1 GiB`。Orin 默认永久锁定 `SEPPIA_DFLASH2_TREE=0`。

---

## `v0.8.3` 核心优化与修复详解

相比 `v0.8.0-orin2`，`v0.8.3-orin2` 在上游 v0.8.3 架构基础上针对 Orin 16-SM（SM87）与 32 GB 统一内存做了七类深度优化与关键修复：

1. **SealKV 32-token 未 seal 漏洞修复（`orin30`，上游 [PR #623](https://github.com/sfumato-ai/seppia/pull/623)）**
   - 在 `include/seppia/kv.h` 引入 SSOT 函数 `kv::seal_pack_block_begin(tokens)` / `kv::seal_pack_block_end(tokens)`，并统一接入 `gqa_pack_paged.cu`、`pack_paged.cu` 与 `loop.cpp`（`ensure_sealkv_private_page`），补齐 32,776 组边界不变量 CPU 穷举单测。
   - 彻底修复 `--quant kv=seal4` 下从 `solo_seal_wide`（DFlash2 宽验证）或 batch 切回 solo `m <= 8` 且跨越 336/368 tokens 时遗留 2 个未 seal block 的显存垃圾问题，确保长代码与长文生成的确定性与正确性。
2. **Qwen4 248K CJK 分段词表 Shortlist（`orin26`–`orin29`）**
   - 默认启用 `SEPPIA_DFLASH2_SEGMENTS=3`（`seg3: 32768/119200/248320, q4=118688`）与 `SEPPIA_DFLASH2_SEG_HYST=0`。
   - 将 Qwen4 248K 词表中的英文前缀与高频 CJK 区间紧凑重排至 `q4=118688` 的 Q4 词表（相较传统 `prefix` 模式 `q4=196096` 减少约 39% 词表显存与访存带宽），并通过 CPU 单元测试完整验证 `mode=0..4` 无重叠、无越界与热区对齐。
   - 同时内置可选档位 `SEPPIA_DFLASH2_SEGMENTS=4`（`32768/149376/248320, q4=148864`，覆盖 `GAP1` 区间）与 `SEPPIA_DFLASH2_SEGMENTS=0`（回退 `prefix` 模式），支持 `SEPPIA_DRAFT_TRACE=1` 输出 `[dflash2_shortlist]` 切档与 `miss_tok` 区域诊断。
3. **输出层 `pruned_unembed` 零回退与 `m=1` 三平面融合（`orin22`–`orin25`）**
   - **恢复 `EmitProb=false` 快速路径**：对齐 SM87 贪心解码无概率输出路径。
   - **消除 `dense_lm_head` 误回退（`fb=none`）**：通过 `single_banned_token()` 快速路径直接处理 `ThinkingBudgetConstraint::Phase::post_close_ban`，避免此前 30%–67% 的调用回退到稠密 `dense_lm_head`。
   - **`m=1` 三平面融合流水线**：默认启用 `SEPPIA_ORIN_M1_PLANE012=1`，将 `m=1` 路由至 `pass1_plane012 + filter<3> + refine_plane3`，消除原 `m=1` 路径多余的 `refine_plane2` 扫描，板端实测稳定提速 **-0.190 ms/call**。
4. **MoE `IQ4_XS` 权重重排与线程束融合（`SEPPIA_ORIN_IQ4_UP=3`）**
   - 默认开启 `SEPPIA_ORIN_IQ4_UP=3`：同一线程束共享输入读取并用整数归约合并部分和，启动时在内存中自动重排 IQ4_XS 索引（不改写磁盘 GGUF 文件），主模型权重、每 token 8 个专家及浮点累加顺序保持不变。
   - 板端同轮单变量对照（`IQ4_UP=3` vs `0`）实锤均值快 **-0.33 ms/spec_rnd**（逐轮 `-0.38 ~ -0.51 ms`）。
   - 同时保留 `skip_fuse_wl=true`（`SEPPIA_S8TC_NO_FUSE_WL`），防止 Orin 16-SM 上因寄存器压力过高导致 occupancy 下降。
5. **DFlash2 投机解码自适应预算（SM87 默认调优）**
   - 内置 Orin 实测最优投机解码参数：`step_cost=0.080`、`c0=0.76`、`p0_min=0.48`、`cum_floor=0.38`、`ema_gate=1.80`、`q4_smem=on`、`ckpt_slots=4/29`，在保证输出质量的同时最大化有效接受长度。
6. **Direct-PLE 批量 `io_uring`、异步预热与 32 GB 统一内存保护**
   - 默认启用 `SEPPIA_DIRECT_IO_BATCH=128`（Direct-PLE `io_uring` 批量提交）、`split_ple=true`、`warm_ple_anchor_cache_async` 以及 CUDA Graph 缓存上限 `step_graphs_.max_entries=12`。
   - 配合 `--ple-io direct --ple-cache 512M` 与 `--quant kv=seal4,vision=int4`，在 `Swap=0` 的 32 GB Orin 上将长上下文 `nvmap_used` 稳定控制在 `25,963,464K`（`<= 26,110,000K`），`POST_LONG` 后仍保有 **`2.167 GiB`** 可用内存且 **`evict=0`**（`draft_ws=25.12 MiB`、`heap=340.3 MiB`）。
7. **零开销前向分层剖析与草稿诊断（`SEPPIA_FWD_PROF=1` / `SEPPIA_DRAFT_TRACE=1`）**
   - 新增 16 桶前向耗时统计及 `head_prof` / `pruned_prof` 子段拆解（含 `fb=` 回退原因追踪），以及 `SEPPIA_DRAFT_TRACE=1` 下的 `[dflash2_shortlist]` 切档日志，默认关闭零额外开销。

---

## `v0.8.3-orin2` 内置默认参数与常用环境变量

下列参数在 `v0.8.3-orin2` 的 Orin SM87 环境下**已默认生效**，日常部署无需手动逐一配置；仅在做 A/B 对照或调试时按需覆盖：

| 环境变量 | SM87 默认值 | 说明 | 调试 / A/B 回退值 |
|---|---:|---|---|
| `SEPPIA_DFLASH2_SEGMENTS` | `3` | Qwen4 248K CJK 分段词表（`seg3: 32768/119200/248320, q4=118688`） | `0`（回退 `prefix`）、`4`（覆盖 `GAP1`，`q4=148864`） |
| `SEPPIA_DFLASH2_SEG_HYST` | `0` | 分段词表切档滞回模式（`0` 无滞回延迟，实测最优） | `1`（滞回防抖）、`2`（仅限步降级） |
| `SEPPIA_DFLASH2_TREE` | `0` | 线性验证模式（Orin 16-SM 上 `1` 慢 9.8% 且内存跌破 `2.1 GiB`） | **不建议开启 `1`** |
| `SEPPIA_DIRECT_IO_BATCH` | `128` | Direct-PLE `io_uring` 批量提交上限 | `64`（保守批量） |
| `SEPPIA_PLE_CACHE_SLRU` | `1` | Direct-PLE 2-segment SLRU 抗扫描缓存策略（真驱逐命中率 `+9.33 pct`） | `0`（回退 FIFO/Clock） |
| `SEPPIA_PLE_EARLY_SUBMIT` | `1` | 线性验证拿到草稿后立即异步提交 Direct-PLE `io_uring` 读 | `0`（回退 `orin31` 时序） |
| `SEPPIA_DFLASH2_SUFFIX_STRICT` | `1` | Hybrid Suffix 严格一致性门槛，避免多分支歧义误覆盖 DFlash2 | `0`（回退上游行为） |
| `SEPPIA_ORIN_GDN_LINEAR_FAST` | `1`（`orin33`） | `TREE=0` 线性验证切回无树 GDN/QSA 快速路径（0 动态 SMEM） | `0`（回退 `orin32` 树内核） |
| `SEPPIA_ORIN_Q8_S8TC_2STAGE` | `1`（`orin33`） | `eff_sms <= 32` 下 `Q8_0` `BT=1` 启用 2-stage 软件预取主循环 | `0`（回退 1-stage） |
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

## 校验并运行 `v0.8.3-orin2` 发布包

### 1. 下载与完整性校验

从 GitHub 下载 [v0.8.3-orin2 发布包及校验文件](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin2)，放在空目录中执行：

```sh
sha256sum -c seppia-orin-sm87-linux-aarch64.tar.gz.sha256
tar xzf seppia-orin-sm87-linux-aarch64.tar.gz
sha256sum -c SHA256SUMS.txt
./seppia-orin-sm87/bin/seppia --help
```

解压后可核对包内 `BASE_COMMIT.txt` 与二进制校验值：
- `version=v0.8.3-orin30`
- `commit=2db56b2d330acfe5388029bdbba344bc5858c920`
- `patch_sha256=7e3a25d8245771e00c823bbc958d2a2722ef7684546e99858be69b3f9e02a923`
- `seppia-orin-sm87-linux-aarch64.tar.gz` SHA-256：`a93f71d3d2a4c504bb1c3f1f4bde167ff38adb46b01ddf7741eea4d01adca999`
- `seppia-orin-sm87/bin/seppia` SHA-256：`c31d0fad33c590a34a1cfa60ec29a3b1fde87adec71a62a2613001733b73f757`

### 2. 配置服务与启动参数

1. 准备主模型（Qwen4 35B A3B IQ4_XS）及配套 [Quant Mind 草稿模型](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50)（校验值见 [docs/BENCH_V080.md](docs/BENCH_V080.md#quant-mind-uncensored-agent-profile)）。
2. 参考服务模板 [deploy/seppia-serve-quant-mind-iq4.service](deploy/seppia-serve-quant-mind-iq4.service)，按本机情况修改用户、工作目录、动态库、可执行文件及模型路径（模板默认仅监听 `127.0.0.1:8080`）。
3. 推荐启动参数保持：
   ```sh
   --ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M
   ```
   > `v0.8.3-orin2` 已内置 `SEPPIA_DFLASH2_SEGMENTS=3`、`SEPPIA_DFLASH2_SEG_HYST=0`、`SEPPIA_DFLASH2_TREE=0`、`SEPPIA_DIRECT_IO_BATCH=128`、`SEPPIA_ORIN_IQ4_UP=3` 与 `SEPPIA_ORIN_M1_PLANE012=1` 默认值，使用 `--ple-cache 512M` 可在 32 GB Orin（`Swap=0`）上维持 `2.16+ GiB` 长文可用内存。**切勿在同一台 32 GB Orin 上并发启动两个模型实例。**
4. 启动验收检查：
   - 日志包含 `shortlist=seg3(32768/119200/248320, q4=118688)`、`pruned_unembed=on` 与 `ckpt_slots=4/29`；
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
| `v0.8.3-orin3`（候选归档） | `v0.8.3-orin32` | `2db56b2d` | [Run 51890296917](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51890296917) | **5 阶段全绿归档**：Direct-PLE SLRU + 早提交重叠 + Suffix 严格门槛 + `/v1/stats` & `/metrics` 全观测 |
| **[v0.8.3-orin2](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin2)** | `v0.8.3-orin30` | `2db56b2d` | [Run 51875272460](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51875272460) | **当前正式推荐**：合入上游 PR #623 SealKV 32-token 漏洞修复 + `seg3` 分段词表 + 零回退 `m=1` 三平面融合 |
| [v0.8.3-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin1) | `v0.8.3-orin29` | `2db56b2d` | [Run 51870366510](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51870366510) | Qwen4 CJK 分段词表 `seg3` + Direct-PLE `batch=128` + 2.178 GiB 长文余量 |
| [v0.8.3-orin-rc1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin-rc1) | `v0.8.3-orin25` | `2db56b2d` | [Run 51797802278](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51797802278) | v0.8.3 首个候选版：零回退 `pruned_unembed` + `m=1` 三平面融合 + 2.145 GiB 长文余量 |
| [v0.8.0-orin2](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin2) | `v0.8.0-orin2` | `aee8a5e0` | [Run 51248576473](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51248576473) | 上代线上稳定基线，引入 IQ4_XS 权重重排与 `SEPPIA_ORIN_IQ4_UP=3` |
| [v0.8.0-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin1) | `v0.8.0-orin1` | `aee8a5e0` | [Run 51071259056](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51071259056) | v0.8 首个 Orin SM87 发布包 |
| [v0.7.0-orin3](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.7.0-orin3) | `v0.7.0-orin3` | v0.7 | — | 历史版本，见 [v0.7 实测报告](docs/BENCH_V070.md) 与 [移植记录](docs/PORT_NOTES.md) |

---

## 历史基线参考（`v0.8.0` 实测数据）

以下章节保留 `v0.8.0` 阶段的完整对照数据，便于纵向追踪从 `v0.7` 到 `v0.8.0` 再到 `v0.8.3-orin2` 的性能演进。详细输入、基准值与质量分数见 [docs/BENCH_V080.md](docs/BENCH_V080.md)。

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
