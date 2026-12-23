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

### Quant Mind Uncensored Agent profile

Use [the service example](../deploy/seppia-serve-quant-mind.service) with the [pinned draft checkpoint](https://huggingface.co/quant-mind/Qwen4-35B-A3B-Dflash2-Uncensored-Agent/tree/f262c6699cda57acbd9230e90fd079b458ce2e50). Check the files before launch. The model.safetensors SHA-256 is `8cee149f1f954958cba8750652266c45e9f6e18d73b5f0606b650bde41ac1255` and the config.json SHA-256 is `62812584d0cb5a1824a8141d7996cd546a97df952fe785a8e6e0c07e96a0801f`. The preset uses the prefix shortlist, draft cap 7, step cost 0.20 and C0 ratio 0.72. Both arms retained the same target weights, context limit and Seal4 KV format.

| Four-round comparison | Paired v0.7 | v0.8 + Quant Mind |
|---|---:|---:|
| Median single-request decode, tokens/s | 71.401 | 76.515 |
| Pooled decode, tokens/s | 72.35 | 75.07 |
| Median warm replay, ms | 416.139 | 374.411 |
| Median first token at 144066 input tokens, s | 80.238 | 77.558 |
| Exact-answer score in each of two processes | 21/32 | 22/32 |

The four candidate round medians were 71.95, 76.82, 78.33 and 76.18 tokens/s. All 12 cold/warm pairs matched and all 32 quality answers reproduced across the two processes. The candidate retained every baseline success. The two engine versions differed on 39 of 44 performance replies. The 7.16% improvement compares request medians. Warm replay time fell by 10.03%.

#### Independent confirmation

We repeated all four rounds with fresh processes and identical settings. For each version, all 108 responses matched their counterparts in the first run by prompt, reply hash, completion length and finish reason. This includes 44 performance requests and 64 quality requests. All four candidate quality checks scored 22/32, and all four controls scored 21/32.

| Control / candidate | Median decode, tokens/s | Median warm replay, ms | Median long first token, s |
|---|---:|---:|---:|
| First run | 71.401 / 76.515 | 416.14 / 374.41 | 80.238 / 77.558 |
| Second run | 71.462 / 76.504 | 415.57 / 374.11 | 80.212 / 77.625 |
| Both runs | 71.462 / 76.504 | 415.92 / 374.33 | 80.233 / 77.580 |

Across all 24 decode requests per version the median improved by 7.06%. Pooled throughput was 72.39 / 75.07 tokens/s. Neither run reached 100 tokens/s on this workload.

#### Quant Mind short-input check

We repeated the same 12 English and Chinese prompts with an independent v0.7 control. Both arms restored all 24 warm prompts and reproduced all 24 cold/warm and 24 cross-process outputs. The candidate improved the median but had slightly lower throughput when aggregating tokens and time across all cold requests.

| Short-input measurement | Paired v0.7 | v0.8 + Quant Mind |
|---|---:|---:|
| Median cold decode, tokens/s | 77.89 | 80.32 |
| Pooled cold decode, tokens/s | 81.96 | 81.21 |
| Median warm replay, ms | 1541.91 | 1508.48 |
| Tasks above 100 tokens/s in both cold runs | 4/12 | 3/12 |

| Task | v0.7 cold runs, tokens/s | Quant Mind cold runs, tokens/s |
|---|---:|---:|
| Explain daytime moon visibility | 60.01 / 60.15 | 58.71 / 58.61 |
| Welcome letter | 75.21 / 75.47 | 66.84 / 66.91 |
| Explain Python deduplication | 103.13 / 103.36 | 91.89 / 91.77 |
| Reservation form test plan | 72.09 / 71.78 | 81.15 / 81.37 |
| Packing line arithmetic | 103.49 / 103.26 | 101.46 / 101.56 |
| Explain CPU caches | 87.89 / 88.18 | 79.49 / 79.45 |
| Meeting recap | 72.76 / 73.01 | 85.58 / 85.51 |
| Monthly calendar JSON | 165.38 / 165.88 | 151.91 / 151.51 |
| Walking itinerary | 80.31 / 80.65 | 70.73 / 70.63 |
| Compare queue and stack | 105.83 / 105.78 | 101.33 / 101.18 |
| Receiving checklist | 66.40 / 66.46 | 67.44 / 67.39 |
| Short mystery | 65.80 / 65.89 | 76.98 / 76.92 |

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

#### Additional Swift workload check

The same 12 English and Chinese prompts used in the original short-input check were run again with a fresh v0.7 control. Each process received a warmup and 12 cold/warm pairs with a 128-token output cap. The order was AB, BA. The two runs of each prompt used independent processes. Both versions fully restored 24/24 warm prompts and reproduced 24/24 cold/warm and 24/24 cross-process replies, including length and finish reason.

| Metric | Paired v0.7 | v0.8 + Swift |
|---|---:|---:|
| Original four-round workload, pooled tokens/s | 72.35 | 73.59 |
| Additional 12 tasks, median cold decode in tokens/s | 77.82 | 77.41 |
| Additional 12 tasks, pooled cold decode in tokens/s | 81.80 | 81.64 |
| Additional 12 tasks, median warm replay in ms | 1541.58 | 1572.36 |
| Tasks above 100 tokens/s in both cold runs | 4/12 | 3/12 |

Pooled speed divides the sum of generated tokens after the first token of each response by the sum of the server's decode times. The median gives equal weight to each request. The original four-round comparison and the additional test show different outcomes, so the Swift profile remains optional.

| Task | v0.7 cold runs, tokens/s | Swift cold runs, tokens/s |
|---|---:|---:|
| Explain daytime moon visibility | 59.76 / 59.96 | 63.78 / 63.79 |
| Welcome letter | 75.25 / 75.19 | 65.04 / 64.94 |
| Explain Python deduplication | 102.93 / 102.98 | 97.28 / 97.42 |
| Reservation form test plan | 71.82 / 71.84 | 79.38 / 79.47 |
| Packing line arithmetic | 103.29 / 103.30 | 112.83 / 112.94 |
| Explain CPU caches | 87.87 / 87.87 | 83.96 / 84.06 |
| Meeting recap | 72.77 / 72.81 | 74.87 / 74.80 |
| Monthly calendar JSON | 165.36 / 165.73 | 146.08 / 146.24 |
| Walking itinerary | 80.44 / 80.39 | 74.60 / 74.62 |
| Compare queue and stack | 105.49 / 105.54 | 105.01 / 105.09 |
| Receiving checklist | 66.26 / 66.24 | 62.81 / 62.87 |
| Short mystery | 65.82 / 65.61 | 75.44 / 75.44 |

### Measurement details

Each run used AB, BA, AB, BA with a fresh engine process per arm. Each process received a warmup request, three pairs of cold and warm 1033-token requests with a 32-token output limit, three decode requests capped at 128 tokens, and one long request capped at one output token. The synthetic input repeats a short list of words and asks for a one-sentence explanation of a radix tree, with per-request markers. The quality set was repeated in the first and fourth rounds and covered math, logic, code reading, text extraction, JSON and long context retrieval.

The client timed complete HTTP replies over loopback with CLOCK_MONOTONIC. Decode throughput uses the server's predicted token rate. Medians pool 24 decode requests, 24 warm replays and eight long requests per version across the two runs. The separate 12 prompts were each run cold and warm in two processes per version. Open-ended tasks were used for timing and repeatability only.

Both versions used the same model, Seal4 KV, a 2048 MiB Direct PLE cache, a 262144-token context limit, INT8 DFlash2 plus suffix drafting, temperature zero, seed 42 and thinking disabled. The v0.8 settings are in deploy/seppia-serve.service. The v0.7 executable used its built-in defaults without the v0.8 overrides.
