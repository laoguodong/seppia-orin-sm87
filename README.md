# Seppia v0.8 中文使用指南

适用于 NVIDIA Orin，运行环境为 Linux AArch64、SM 8.7、CUDA 12.2 和 Ubuntu 20.04 ABI。

这是经过修改的 Seppia，采用 **[Business Source License 1.1](LICENSE)**。用于生产环境前，请阅读许可条款和[第三方声明](THIRD_PARTY_NOTICES.txt)。安装包不含模型权重。

## 选哪个版本

在 32 GB Orin 上使用同一套 Qwen4 35B A3B 主模型权重，主分支的 **IQ4_XS + Quant Mind** 配置两次正式测试分别达到 **77.80 和 77.72 tok/s**。合并 24 次单请求解码后，中位数为 **77.76 tok/s**，比上一版 Quant Mind 高 1.64%，比同期 v0.7 高 8.72%。目前还没有稳定超过 100 tok/s。

| 运行配置 | 所需程序 | 解码中位数（tok/s） | 热请求耗时中位数（ms） |
|---|---|---:|---:|
| [IQ4_XS + Quant Mind](deploy/seppia-serve-quant-mind-iq4.service) | 含新补丁的 main 构建 | **77.76** | **368.94** |
| [Quant Mind](deploy/seppia-serve-quant-mind.service) | v0.8.0-orin1 | 76.50 | 374.33 |
| [Swift](deploy/seppia-serve-swift.service) | v0.8.0-orin1 | 74.57 | 393.00 |
| [原始配置](deploy/seppia-serve.service) | v0.8.0-orin1 | 72.67 | 406.12 |

每行都有独立的 v0.7 对照。Swift 做了一次四轮测试，其余配置各做了两次。各次测试的输入、基准值和质量分数见[实机测试报告](docs/BENCH_V080.md)。

## 在 Orin 上启用 IQ4_XS 优化

1. 从 [main 构建记录](https://github.com/laoguodong/seppia-orin-sm87/actions/workflows/build-orin.yml?query=branch%3Amain) 下载包含新补丁且已成功的构建，或按下方说明自行编译。已发布的 [v0.8.0-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin1) 程序不支持新开关。
2. 单独准备 [Quant Mind 草稿模型](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50)，按[报告中的校验值](docs/BENCH_V080.md#quant-mind-uncensored-agent-profile) 核对文件。
3. 使用 [IQ4_XS 服务模板](deploy/seppia-serve-quant-mind-iq4.service)，按本机情况修改用户、用户组、工作目录、动态库、程序、主模型、PLE 分片、视觉投影和草稿模型路径。模板仅监听 `127.0.0.1:8080`。
4. 确认模板中有 `SEPPIA_ORIN_IQ4_UP=3`。这项优化让同一线程束共享输入读取，并用整数归约合并部分和。主模型权重、每个 token 的 8 个专家以及浮点累加顺序都保持不变。将该值设为 `0` 可恢复原计算路径。
5. 启动时检查日志中是否有 `pruned_unembed=ready` 和 `shortlist=prefix`。实测在启动前至少有 26 GiB 可用 nvmap 内存，Direct PLE 缓存为 2048 MiB，KV 格式为 Seal4，上下文上限为 262144 token。内存不足时可降低上下文上限，并重新测量性能。

两次测试各 108 条回复均与此前的 v0.8 Quant Mind 配置一致。四次质量检查均为 22/32，保留了 v0.7 答对的全部 21 题。另测的 12 项中英文任务中，只有 3 项连续两次超过 100 tok/s。[逐项数据和测试限制](docs/BENCH_V080.md#iq4_xs-expert-optimization) 可帮助判断对实际任务的收益。

## 校验并运行发布包

从 GitHub 下载 [v0.8.0-orin1 发布包及校验文件](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin1)，放在空目录中执行以下命令。

```sh
sha256sum -c seppia-orin-sm87-linux-aarch64.tar.gz.sha256
tar xzf seppia-orin-sm87-linux-aarch64.tar.gz
sha256sum -c SHA256SUMS.txt
./seppia-orin-sm87/bin/seppia --help
```

发布包内的 `deploy/seppia-serve.service` 是原始配置。仅替换程序不会启用所有调优参数。使用主分支提供的其他模板时，也需要填写本机路径。

- **原始配置** 为裁剪后的输出层预留显存，避免槽位预算变化导致贪心解码路径切换。它改进了 Q4 候选词映射，让 Direct PLE 读取与 GPU 计算重叠，并对最多 127 行的小矩阵启用专用路径。完全命中同一缓存命名空间中的纯文本提示时，可恢复检查点保存的 logits。每次请求仍单独采样并生成回复。
- **Quant Mind** 使用同一发布程序和独立的草稿权重。正式解码比同期 v0.7 快 7.06%。在 12 项短输入任务中，中位数从 77.89 升至 80.32 tok/s，按总量计算的吞吐从 81.96 降至 81.21 tok/s。详见[独立复测](docs/BENCH_V080.md#independent-confirmation)。
- **Swift** 使用[单独的草稿权重](https://huggingface.co/quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent/tree/5dcb183664c91f07c2ceeab8190d1a47d80e19f3)，草稿上限为 7，步长成本为 0.18。在 12 项短输入任务中，解码中位数为 77.41 tok/s，同期 v0.7 为 77.82 tok/s。建议先用自己的输入验证。[查看 Swift 对照结果](docs/BENCH_V080.md#swift-draft-profile)。

<a id="rebuild-from-source"></a>
## 从源码构建

在仓库根目录执行 `bash scripts/prepare-seppia.sh seppia-src`，拉取[固定版本源码](https://github.com/laoguodong/seppia/commit/aee8a5e096a60905b04a8b45b424621ada2ba3cf) 并应用校验过的补丁。后续 ARM64 容器、编译器、CMake 参数、ABI 检查和打包步骤见[构建工作流](https://github.com/laoguodong/seppia-orin-sm87/blob/main/.github/workflows/build-orin.yml)。编译无需模型权重。

v0.8.0-orin1 的可执行文件来自[构建 51071259056](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51071259056)。发布时更新了版本信息、服务示例、文档和声明，可执行文件保持不变。

历史资料包括 [v0.7 发布包](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.7.0-orin3)、[v0.7 实测报告](https://github.com/laoguodong/seppia-orin-sm87/blob/main/docs/BENCH_V070.md) 和[移植记录](https://github.com/laoguodong/seppia-orin-sm87/blob/main/docs/PORT_NOTES.md)。
