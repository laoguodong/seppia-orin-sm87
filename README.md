# Seppia for NVIDIA Orin (SM 8.7)

[![Release](https://img.shields.io/github/v/release/laoguodong/seppia-orin-sm87?label=latest)](https://github.com/laoguodong/seppia-orin-sm87/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Linux%20AArch64%20SM%208.7-76b900)](https://github.com/laoguodong/seppia-orin-sm87/actions)
[![CUDA](https://img.shields.io/badge/CUDA-12.2%20%7C%20GLIBC%20%E2%89%A4%202.31-blue)](BASE_COMMIT.txt)
[![License](https://img.shields.io/badge/license-BUSL--1.1-orange)](LICENSE)

面向 **NVIDIA Orin 32 GB（统一内存、`Swap=0`）** 深度调优的 [Seppia](https://github.com/sfumato-ai/seppia) 构建与补丁仓库，原生支持 **Linux AArch64 / SM 8.7 / CUDA 12.2 / Ubuntu 20.04 ABI（`GLIBC <= 2.31`）**。

> 本仓库为修改版 Seppia，遵循 **[Business Source License 1.1](LICENSE)**；用于生产环境前请阅读许可条款与[第三方声明](THIRD_PARTY_NOTICES.txt)。发布包不含模型权重。

---

## 核心特性（`v0.8.3-orin4`）

- **单卡 32 GB 跑满 Qwen4-35B-A3B 全栈**：`IQ4_XS` 主模型 + `DFlash2` 投机草稿（自动混合精度 `int8/int4`）+ `256K SealKV (seal4)` + `Direct-PLE (Q8_0)` + `Vision (int4)`，长文压测后仍保留 **`2.21 GiB`** 可用内存且 **`evict=0`**。
- **Hybrid Suffix 智能门槛（`orin4` 默认 `MIN_LEN=10`）**：精准过滤 `ml=7/8` 短后缀对 JSON 键名与代码结构的误抢占，在 100% 字节无损下同步拉升 **`AGENT_JSON` `+4.9 tok/s`**、**`CODE_EDIT` `+2.2 tok/s`**、**`CODE_WARM` `+2.0 tok/s`**。
- **Direct-PLE 2-Segment SLRU + 异步早提交**：抗扫描缓存策略在真实驱逐压测下命中率提升 **`+9.33 pct`**、磁盘读与 miss 降低 **`-23.1%`**、等待耗时降低 **`-15.6%`**。
- **Qwen4 CJK 分段词表（`seg3`）+ 零回退 `pruned_unembed`**：`m=1` 三平面融合，`r=1..8` 全行宽零回退（`fb=none`），兼容上游 [PR #623](https://github.com/sfumato-ai/seppia/pull/623) SealKV 边界修复。
- **开箱即用 & 完整可观测性**：所有 Orin SM87 最优参数均已固化为默认值，无需额外堆叠环境变量；`/v1/stats` 与 `/metrics` 完整暴露 PLE 缓存与推理指标。

---

## 实测性能总览（32 GB Orin，`Swap=0`）

测试环境：Swift-Qwen4-35B-A3B (`UD-IQ4_XS`) + Quant Mind Swift DFlash2 + `--ctx 262144 --quant kv=seal4,vision=int4 --ple-io direct --ple-cache 512M`（确定性题 `temp=0, seed=42`）。

| 指标 | `v0.8.0-orin2` | `v0.8.3-orin2` | `v0.8.3-orin3` | **`v0.8.3-orin4`（最新）** |
|---|---:|---:|---:|---:|
| **`Core 5` 均值（tok/s）** | 106.02 | 107.66 | 107.71 | **110.08** |
| `AGENT_JSON` 裸 JSON（tok/s / acc） | — | 135.5 | 135.8 (`3.66`) | **140.5–140.8 (`3.86`)** |
| `CODE_EDIT` 640t（tok/s / acc） | — | — | 206.8 (`6.68`) | **208.5–208.6 (`6.79`)** |
| `CODE_WARM`（tok/s / acc） | 121.6 | 135.5 | 136.5 (`3.62`) | **138.3–138.5 (`3.70`)** |
| `MATH_WARM`（tok/s / acc） | 138.1 | 132.9 | 133.5 (`3.77`) | **133.5 (`3.77`)** |
| `ZH_WARM`（tok/s / acc） | 76.5 | 75.1 | 75.1 (`1.03`) | **75.1 (`1.03`)** |
| `VISION_QA` #1 / #2 / #3（tok/s） | 156.9 | 145.9 / 168.8 / 169.0 | 148.5 / 168.7 / 168.8 | **同 `orin3`** |
| `POST_LONG nvmap_used`（红线 `<= 26.11M K`） | — | 25,963,464K | 25,963,464K | **25,911,100K** |
| `POST_LONG MemAvailable`（红线 `>= 2.1 GiB`） | ~1.35 GiB | 2.167 GiB | 2.166 GiB | **2.207 GiB (`evict=0`)** |

---

## 快速开始：一键复现最优生产配置

### 1. 下载并校验 `v0.8.3-orin4` 发布包

从 [v0.8.3-orin4 Release](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin4) 下载发布包与校验文件，放入空目录执行：

```sh
sha256sum -c seppia-orin-sm87-linux-aarch64.tar.gz.sha256
tar xzf seppia-orin-sm87-linux-aarch64.tar.gz
sha256sum -c SHA256SUMS.txt
./seppia-orin-sm87/bin/seppia --help
```

`v0.8.3-orin4` 关键校验值（SHA-256）：
- `seppia-orin-sm87-linux-aarch64.tar.gz`：`6e3060e4a9ed98cfd36a2a2b1686b4c6fdd09699ce5f80396d5dd78e437a4b6e`
- `seppia-orin-sm87/bin/seppia`：`23c1f08de233b61b5e1423f2b5455c018c6a67b28a79bd6926dae3e4ba733fca`
- `patches/seppia-orin-sm87.patch`：`c7dc9455201160ecd206b646f0caab7f7054239d2d1cb1e26630a0d15f01d07c`

### 2. 下载配套模型与草稿权重（全套清单）

| 组件 | 推荐下载地址 | 选择文件 / 说明 |
|---|---|---|
| **主模型（`IQ4_XS` 第一分片）** | [OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF)（本仓库实测同款）<br>或官方原版：[unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) | 下载 `UD-IQ4_XS` **第 1 分片**（约 19–20 GiB，主权重全驻留统一内存） |
| **外部 PLE 词表（`--ple-path`）** | 同上任意仓库的 `UD-Q8_K_XL` / `Q8_0` 第 2 分片 | 推荐 **Q8 精度第 2 分片**（约 20.27 GiB，`--ple-io direct` 零显存占用直读磁盘；磁盘紧张也可用 `UD-IQ4_XS` 第 2 分片约 10.73 GiB） |
| **DFlash2 草稿 — 配套 Swift 主模型** | **本仓库 `orin3/orin4` 实测同款**：[quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent](https://huggingface.co/quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent/tree/5dcb183664c91f07c2ceeab8190d1a47d80e19f3)<br>备选：[quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50) | 使用 Swift 系列主模型（如 `Swift-Qwen4-35B-A3B-Uncensored-Heretic`）时选此项；`model.safetensors` SHA-256 为 `0aea4af2...`（Swift 版）或 `8cee149f...`（Uncensored-Agent 版） |
| **DFlash2 草稿 — 配套原版千问主模型** | **官方原版首选**：[RadixArk/Qwen4-35B-A3B-Dflash2](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2) | 使用原版 `Qwen4-35B-A3B`（如 `unsloth/Qwen4-35B-A3B-GGUF`）时选此项，输出分布对齐度最高。<br>**通用红线**：以上均须下载原版 BF16 目录（`model.safetensors` + `config.json`），**切勿使用第三方预量化 W4 包**，由 Seppia 启动时自动在线混合量化（`format=int8, proj=int4, ctx=int8`） |
| **视觉编码器（`--vision-path`，可选）** | [mmproj-BF16.gguf（unsloth/Qwen4-35B-A3B-GGUF）](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/blob/main/mmproj-BF16.gguf) | 约 903 MB，配合 `--quant vision=int4` 按层流式加载 |

### 3. 直接运行最优生产配置（复制即用）

`v0.8.3-orin4` 已将全部 Orin SM87 最优调优开关内置固化为默认值，**无需设置任何 `SEPPIA_*` 环境变量**，直接启动即可复现上表满血性能：

```sh
MALLOC_ARENA_MAX=2 MALLOC_MMAP_THRESHOLD_=131072 \
LD_LIBRARY_PATH=/var/lib/llm/seppia/lib:/var/lib/llm/cuda122/lib64 \
/var/lib/llm/seppia/bin/seppia serve /path/to/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf \
  --ple-path /path/to/Qwen4-35B-A3B-UD-Q8_K_XL-00002-of-00002.gguf \
  --vision-path /path/to/mmproj-BF16.gguf \
  --drafter dflash2 --drafter-path /path/to/Swift-Qwen4-35B-A3B-Dflash2-Agent \
  --ctx 262144 --quant kv=seal4,vision=int4 \
  --ple-io direct --ple-cache 512M \
  --thinking-answer-reserve 512 --thinking-loop-guard on \
  --kv-disk off --kv-host-budget off --no-kv-grow --no-qcache \
  --host 127.0.0.1 --port 8080 --model-id qwen4-35b-a3b --log-level INFO
```

> **systemd 部署模板**：可直接套用已同步更新的 [deploy/seppia-serve-quant-mind-iq4.service](deploy/seppia-serve-quant-mind-iq4.service)（只需替换模型路径与运行用户）。**切勿在同一台 32 GB Orin 上并发启动两个模型实例。**

### 4. 启动验收检查

启动后核对以下 3 项即代表最优配置已完整生效：
1. 日志出现：`format=int8 (proj=int4, ctx=int8)`、`shortlist=seg3(32768/119200/248320, q4=118688)`、`pruned_unembed=on`、`ckpt_slots=4/29`；
2. 健康检查：`curl -fsS http://127.0.0.1:8080/health` 返回 `200 ok`；
3. 状态接口：`curl -fsS http://127.0.0.1:8080/v1/stats` 中 `.ple_cache` 正常返回且 `evict=0`。

---

## 内置默认参数与常用环境变量

下列参数在 Orin SM87 上已默认生效，日常部署**无需手动设置**；仅在压测或 A/B 对照时按需覆盖：

| 环境变量 | SM87 默认值 | 作用说明 |
|---|---:|---|
| `SEPPIA_DFLASH2_SUFFIX_STRICT` | `1` | Hybrid Suffix 一致性门槛，避免多分支歧义覆盖 DFlash2 |
| `SEPPIA_DFLASH2_SUFFIX_MIN_LEN` | `10` | Suffix 覆盖最小匹配长度（过滤 `ml<=9` 误抢占，设为 `0` 回退旧行为） |
| `SEPPIA_DFLASH2_SEGMENTS` | `3` | Qwen4 248K CJK 分段词表（`seg3`），`0` 回退 prefix |
| `SEPPIA_DFLASH2_TREE` | `0` | 线性验证（Orin 16-SM 上开启树验证 `1` 会降速且耗尽内存余量） |
| `SEPPIA_PLE_CACHE_SLRU` | `1` | Direct-PLE 2-segment SLRU 抗扫描缓存策略 |
| `SEPPIA_PLE_EARLY_SUBMIT` | `1` | 拿到草稿后立即异步提交 Direct-PLE `io_uring` 读 |
| `SEPPIA_DIRECT_IO_BATCH` | `128` | Direct-PLE `io_uring` 批量提交上限 |
| `SEPPIA_ORIN_M1_PLANE012` | `1` | `m=1` `pruned_unembed` 三平面融合 |
| `SEPPIA_ORIN_IQ4_UP` | `3` | IQ4_XS MoE 线程束共享输入 + 整数归约优化 |

<details>
<summary>展开查看高级微调与诊断环境变量</summary>

| 环境变量 | SM87 默认值 | 说明 |
|---|---:|---|
| `SEPPIA_DFLASH2_SEG_HYST` | `0` | 分段词表切档滞回模式（`0` 实测最优） |
| `SEPPIA_DFLASH2_STEP_COST` | `0.080` | DFlash2 投机步长成本系数 |
| `SEPPIA_DFLASH2_C0_RATIO` | `0.76` | DFlash2 首步代价比例 |
| `SEPPIA_DFLASH2_P0_MIN` | `0.48` | DFlash2 首步最小接受概率阈值 |
| `SEPPIA_DFLASH2_CUM_FLOOR` | `0.38` | DFlash2 累积接受概率下限 |
| `SEPPIA_DFLASH2_EMA_GATE` | `1.80` | DFlash2 EMA 门控阈值 |
| `SEPPIA_DFLASH2_Q4_SMEM` | `1` | DFlash2 Q4 共享内存加速路径 |
| `SEPPIA_DFLASH2_CKPT_SLOTS` | `4/29` | DFlash2 检查点槽位配置 |
| `SEPPIA_GRAPH_CACHE_CAP` | `12` | `step_graphs_.max_entries` 上限 |
| `SEPPIA_FWD_PROF` | `0` | 设为 `1` 输出 16 桶前向耗时与 `head_prof` |
| `SEPPIA_DRAFT_TRACE` | `0` | 设为 `1` 输出草稿逐轮、`[dflash2_shortlist]` 与 `[dflash2_suffix]` 日志 |
| `SEPPIA_DRAFT_TRACE_LIMIT` | `15` | `SEPPIA_DRAFT_TRACE=1` 时逐轮日志打印上限 |

</details>

---

## 从源码构建

在仓库根目录执行以下命令，拉取固定上游基线 [`sfumato-ai/seppia@2db56b2d`](https://github.com/sfumato-ai/seppia/commit/2db56b2d330acfe5388029bdbba344bc5858c920) 并应用经 SHA-256 校验的补丁：

```sh
bash scripts/prepare-seppia.sh seppia-src
```

完整的 ARM64 容器（`nvidia/cuda:12.2.2-devel-ubuntu20.04`）、CMake 参数、`GLIBC <= 2.31` 检查及打包流程见 [.github/workflows/build-orin.yml](.github/workflows/build-orin.yml)。编译无需模型权重。

---

## 版本演进与消融归档

| 发布版本 | 上游基线 | CI 构建 | 核心变更 |
|---|---|---|---|
| **[v0.8.3-orin4](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin4)** | `2db56b2d` | [Run 51927191458](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51927191458) | **当前推荐**：固化 `SEPPIA_DFLASH2_SUFFIX_MIN_LEN=10`（`AGENT_JSON +4.9`、`CODE_EDIT +2.2`、`CODE_WARM +2.0` 严格无损）+ `SEPPIA_DRAFT_TRACE_LIMIT` |
| [v0.8.3-orin3](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin3) | `2db56b2d` | [Run 51913705878](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51913705878) | Direct-PLE 2-segment SLRU + 早提交重叠 + `SUFFIX_STRICT=1` + `/v1/stats` & `/metrics` 全观测 |
| [v0.8.3-orin2](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin2) | `2db56b2d` | [Run 51875272460](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51875272460) | 合入上游 PR #623 SealKV 32-token 边界修复 |
| [v0.8.3-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.3-orin1) | `2db56b2d` | [Run 51870366510](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51870366510) | Qwen4 CJK 分段词表 `seg3` + Direct-PLE `batch=128` + 2.17+ GiB 长文余量 |
| [v0.8.0-orin2](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin2) | `aee8a5e0` | [Run 51248576473](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51248576473) | 上代稳定基线：IQ4_XS 权重重排与 `SEPPIA_ORIN_IQ4_UP=3` |
| [v0.7.0-orin3](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.7.0-orin3) | v0.7 | — | 历史版本，见 [docs/BENCH_V070.md](docs/BENCH_V070.md) 与 [docs/PORT_NOTES.md](docs/PORT_NOTES.md) |

<details>
<summary>展开查看 Orin SM87 关键消融实验结论（已否决项，避免重复踩坑）</summary>

- **`drafter=int4`（否决，维持默认 `int8`）**：默认 `int8` 本身已是 `proj=int4, ctx=int8` 混合精度；强切 `int4` 会使 `Core 5 -2.72`、`AGENT_JSON -15.9`（破坏裸 JSON），且稳态 `POST_LONG nvmap` 反涨 `+268.5 MiB` 击穿双内存红线。
- **`SEPPIA_DFLASH2_TREE=1`（否决，维持 `0`）**：Orin 16-SM / 204 GB/s 带宽下树验证全面降速（`-9.8%`）且长文可用内存跌破 `2.1 GiB`。
- **`SEPPIA_DFLASH2_STEP_COST > 0.080` / `P0_MIN > 0.48`（否决）**：实测 `0.10 / 0.12 / P0=0.54` 均拖慢 `CODE_WARM`（`-12.5 ~ -15.0 tok/s`），`Core 5` 净亏 `-1.96 ~ -6.74`。
- **`SEPPIA_ORIN_Q8_S8TC_2STAGE` 与 `SEPPIA_ORIN_GDN_LINEAR_FAST`（`orin33` 已移除）**：2-stage 预取在 16-SM 下增加寄存器压力导致全行宽变慢；GDN `g16` 与 QSA `splits=16` 路径在 4/5 确定性题引发贪心分叉并破坏 `AGENT_JSON` 裸 JSON。
- **`SEPPIA_ORIN_S8TC_L2_EVICT=1`（无效，维持 `-1`）**：Orin 4 MB 小 L2 下差异 `<= 0.02 ms`。

</details>

<details>
<summary>展开查看 Orin SM87 前向分层耗时拆解（r=1..8，SEPPIA_FWD_PROF=1，单位 ms）</summary>

| `rows` | `hc_attn` | `gdn_proj` | `gdn_rec` | `gdn_out` | `qsa_proj` | `qsa_attn` | `qsa_out` | `hc_mlp` | `moe_router` | `moe_s8tc` | `head` | `sum` |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `r=1` | 1.631 | 3.615 | 1.191 | 2.062 | 1.352 | 0.364 | 0.727 | 1.617 | 1.074 | 4.511 | 1.474 | **20.330** |
| `r=3` | 1.819 | 3.712 | 2.019 | 2.085 | 1.390 | 0.476 | 0.735 | 1.781 | 1.037 | 8.805 | 1.741 | **26.416** |
| `r=4` | 1.825 | 3.719 | 2.304 | 2.089 | 1.392 | 0.512 | 0.735 | 1.788 | 1.029 | 10.475 | 1.704 | **28.424** |
| `r=6` | 1.841 | 3.747 | 2.895 | 2.101 | 1.414 | 0.670 | 0.756 | 1.806 | 0.984 | 13.485 | 2.011 | **32.659** |
| `r=8` | 1.856 | 3.851 | 3.483 | 2.102 | 1.418 | 0.834 | 0.762 | 1.828 | 0.941 | 16.056 | 2.092 | **36.279** |

</details>

<details>
<summary>展开查看历史 v0.8.0 基线参考数据</summary>

详细测试脚本与基准值见 [docs/BENCH_V080.md](docs/BENCH_V080.md)。

| 测试场景（输出上限） | `v0.7` 原配置 | `v0.8.0-orin1` + QM | `v0.8.0-orin2` + QM |
|---|---:|---:|---:|
| 中文冷启动（256） | 66.10 | 69.88 | 72.52 |
| 中文热请求（256） | 74.45 | 73.42 | 76.51 |
| 代码生成（256） | 119.85 | 115.05 | 121.60 |
| Agent 思考（384） | 133.73 | 133.14 | 141.70 |
| 数学推理（384） | 128.46 | 130.51 | 138.05 |
| 4K 预填充 / 解码（128） | 2,052.2 / 50.12 | 2,171.1 / 53.14 | 2,212.4 / 54.72 |
| 视觉问答（128） | 120.89 | 148.50 | 156.87 |

</details>
