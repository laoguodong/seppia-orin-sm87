## Seppia v0.8.0-orin1 for NVIDIA Orin

Linux AArch64, SM 8.7, CUDA 12.2, Ubuntu 20.04 ABI. Modified Seppia under **Business Source License 1.1**. See LICENSE and THIRD_PARTY_NOTICES.txt in the archive. Model weights are separate.

This build fixes inconsistent greedy output across engine restarts caused by the memory budget for the pruned output head. It also improves DFlash2 Q4 shortlist handling, overlaps Direct PLE reads with compute and restores prompt logits on eligible full text cache hits. Use the supplied service example to enable the measured settings. Adjust paths, permissions and memory budgets for your board.

### Single-request results

Two independent four-round comparisons with the same Qwen4 35B A3B weights on one 32 GB Orin. The first value in each cell is the existing v0.7.0 binary. The second is v0.8.0-orin1.

| Run | Decode, tokens/s | Warm replay, ms | 144066-token first token, s |
|---|---:|---:|---:|
| 1 | 71.487 / 72.665 | 415.86 / 406.12 | 80.21 / 77.65 |
| 2 | 71.455 / 72.670 | 415.60 / 406.12 | 80.25 / 77.57 |
| Pooled median | 71.462 / 72.670 | 415.86 / 406.12 | 80.21 / 77.59 |

Median decode improved by 1.69% and median warm replay time fell by 2.34%. One local exact-answer regression set scored 22/32 versus 21/32, retaining all previously solved questions. All 108 paired responses within each version reproduced across independent runs, including length and stop reason. Answers may differ between versions.

A separate set of 12 English and Chinese tasks with 128 generated tokens measured 77.92 / 82.04 tokens/s and 1542.10 / 1484.10 ms for warm replay. Each version restored all 24 warm prompts. Short-prompt prefill alone took 1.20 / 3.28 ms. These are workload-specific results.

### Verification

The executable is byte-identical to the one tested from [CI run 51071259056](https://github.com/laoguodong/seppia-orin-sm87/actions/runs/51071259056). The distribution includes updated release metadata, notices and a loopback-only service example. Verify the archive and extracted executable with the supplied checksums.

- Executable SHA-256 `5043e2769369c62627cb51df24e9b39097420f6cd3ddb9705f9ecf11170155ad`
- Base source `aee8a5e096a60905b04a8b45b424621ada2ba3cf`
- Patch SHA-256 `d6ef3a09bd41ec81fbf20bda14d5a6a7ce6c7fe4c9eae8ab0a29bb97f1428465`

### Swift draft profile

The [Orin v0.7 comparison by hkebei](https://github.com/hkebei/seppia-orin-sm87/blob/323dff736645967d802ae4eeab3800b9d328037f/docs/BENCH_V070_ORIN3.md) motivated a separate Swift draft experiment. We retained the same Heretic UD-IQ4_XS target, Q8_K_XL PLE shard, v0.8.0-orin1 engine and 262144 context limit used in our original test. Only the candidate draft weights, maximum draft length and step cost changed from the previous v0.8 profile.

| Single-request measurement | Paired v0.7 baseline | v0.8 + Swift |
|---|---:|---:|
| Median decode, tokens/s | 71.536 | 74.569 |
| Median warm replay, ms | 415.808 | 392.997 |
| Median first token at 144066 input tokens, s | 80.263 | 77.553 |
| Local quality, two independent runs | 21/32 twice | 22/32 twice |

The four candidate decode medians were 73.45, 75.59, 74.86 and 74.08 tokens/s. The 12 cold/warm pairs reproduced exactly, including length and stop reason. All 32 quality replies were stable across the two fresh processes, with no regression on previously solved items. The two engine versions returned different output on 40 of the 44 performance requests.

Use [quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent](https://huggingface.co/quant-mind/Swift-Qwen4-35B-A3B-Dflash2-Agent/tree/5dcb183664c91f07c2ceeab8190d1a47d80e19f3) as the draft directory. Its model.safetensors SHA-256 is `0aea4af218fe7d7ce29ec34a4e44e1adc3705f9d53cd366ba6b84e8023a5145e`. Use `SEPPIA_DRAFT_TOKENS=7` and `SEPPIA_DFLASH2_STEP_COST=0.18`. Keep the prefix shortlist and C0 ratio 0.70. The draft weights are distributed separately by their publisher. The original profile remains available for comparison.

### Measurement details

Each run used AB, BA, AB, BA with a fresh engine process per arm. Each process received a warmup request, three pairs of cold and warm 1033-token requests with a 32-token output limit, three decode requests capped at 128 tokens, and one long request capped at one output token. The synthetic input repeats a short list of words and asks for a one-sentence explanation of a radix tree, with per-request markers. The quality set was repeated in the first and fourth rounds and covered math, logic, code reading, text extraction, JSON and long context retrieval.

The client timed complete HTTP replies over loopback with CLOCK_MONOTONIC. Decode throughput uses the server's predicted token rate. Medians pool 24 decode requests, 24 warm replays and eight long requests per version across the two runs. The separate 12 prompts were each run cold and warm in two processes per version. Open-ended tasks were used for timing and repeatability only.

Both versions used the same model, Seal4 KV, a 2048 MiB Direct PLE cache, a 262144-token context limit, INT8 DFlash2 plus suffix drafting, temperature zero, seed 42 and thinking disabled. The v0.8 settings are in deploy/seppia-serve.service. The v0.7 executable used its built-in defaults without the v0.8 overrides.
