# Seppia v0.8.0-orin1

NVIDIA Orin · Linux AArch64 · SM 8.7 · CUDA 12.2 · Ubuntu 20.04 ABI

This is a modified Seppia build. **[Business Source License 1.1](LICENSE)** applies. Review the production use terms and [third-party notices](THIRD_PARTY_NOTICES.txt) before use. No model weights are included.

This release reserves headroom for the Qwen4 pruned output layer so changes in the slot budget do not silently switch the greedy decoding path. It updates compact Q4 shortlist mapping, overlaps Direct PLE with GPU work, and enables optional prompt checkpoint logits. The latter restore a complete matching text prompt in the same cache namespace and still sample and decode each response. The preset also uses the small matrix path for up to 127 rows.

[Download v0.8.0-orin1](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.8.0-orin1) · [Previous v0.7 release](https://github.com/laoguodong/seppia-orin-sm87/releases/tag/v0.7.0-orin3)

On a 32 GB Orin with Qwen4 35B A3B, two independent paired runs measured **72.67 tokens/s** median single-request decode with the supplied profile, up from 71.46. Warm replay fell from 415.86 to 406.12 ms. The local regression set retained all 21 previously correct answers and gained one. Results vary with prompt and model.

## Optional Quant Mind DFlash2 profile

The [Quant Mind Uncensored Agent profile](deploy/seppia-serve-quant-mind.service) reached **76.50 tokens/s** median single-request decode across two independent four-round runs, up 7.06% from 71.46 on v0.7. Warm replay fell from 415.92 to 374.33 ms. All 108 candidate replies reproduced across runs. Four checks scored 22/32 each, retaining every previously correct answer. This profile uses the released v0.8.0-orin1 binary with [separate draft weights](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50). The target model is unchanged.

On 12 additional English and Chinese tasks, the median rose from 77.89 to 80.32 tokens/s while pooled throughput fell from 81.96 to 81.21 tokens/s. Only three tasks exceeded 100 tokens/s in both runs. See [the settings and workload breakdown](docs/BENCH_V080.md#quant-mind-uncensored-agent-profile). The release archive still contains the original profile.

## Optional Swift DFlash2 profile

Using the **same v0.8.0-orin1 executable** with the [Swift draft weights](https://huggingface.co/quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent/tree/5dcb183664c91f07c2ceeab8190d1a47d80e19f3), a draft limit of 7 and step cost 0.18 reached **74.57 tokens/s** in a separate four-round comparison. Warm replay took **393.00 ms**. Both quality runs scored 22/32 with no lost baseline answers. The target model and KV format stayed unchanged. This is a configuration option for users with the separate draft weights.

On a separate set of 12 English and Chinese tasks, Swift measured **77.41 tokens/s** median against 77.82 for v0.7. It also took 1572 ms for warm replay against 1542 ms. Only three tasks exceeded 100 tokens/s in both Swift runs. Keep the original profile for general use and measure Swift on your workload before switching.

Use [the Swift service example](deploy/seppia-serve-swift.service) from this branch and set its placeholder paths. The archive contains the original profile. See [the comparison and checksums](docs/BENCH_V080.md#swift-draft-profile) before comparing results across machines.

## Verify and run

Download the Linux archive and its checksum from the GitHub release. From a clean directory run

```sh
sha256sum -c seppia-orin-sm87-linux-aarch64.tar.gz.sha256
tar xzf seppia-orin-sm87-linux-aarch64.tar.gz
sha256sum -c SHA256SUMS.txt
./seppia-orin-sm87/bin/seppia --help
```

Use the included deploy/seppia-serve.service as an example. Set the local user, group, library paths, working directory, model, PLE shard, vision projector and DFlash2 directory for your system. The service binds to loopback. The measured profile assumes a 32 GB Orin, at least 26 GiB available nvmap memory at launch, a 2048 MiB Direct PLE cache, Seal4 KV and 262144 context tokens. Reduce context if needed. Check startup logs for `pruned_unembed=ready` and `shortlist=prefix`. The executable alone does not activate all these tuning options.

## Rebuild from source

Run `bash scripts/prepare-seppia.sh seppia-src` to fetch [the pinned source](https://github.com/laoguodong/seppia/commit/aee8a5e096a60905b04a8b45b424621ada2ba3cf) and apply the checked patch. The build workflow records the ARM64 container, compiler versions, CMake options, ABI checks and packaging steps. No source checkout of the model weights is required for the build. The older benchmark and port notes under docs describe v0.7.

The release executable comes from [build 51071259056](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51071259056). Its binary is unchanged. The distribution replaces the older build metadata, example unit and documentation, and includes notices for the pinned v0.8 source.

## Board validation

See [the results and limitations](docs/BENCH_V080.md). These are single-request measurements for the supplied profile. The two engine versions can return different answers.
