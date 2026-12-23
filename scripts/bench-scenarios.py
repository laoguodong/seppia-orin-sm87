#!/usr/bin/env python3
"""在本机已启动的 Seppia 实例上执行七场景基准，并支持可选的并发吞吐与长上下文 TTFT 压测。仅使用标准库。"""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import secrets
import struct
import time
import urllib.request
import zlib


def vision_fixture():
    """生成固定的 64×64 RGB 测试信号，无外部文件依赖。"""
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    red, blue = b"\xff\x00\x00", b"\x00\x00\xff"
    edge = b"\x00" + red * 64
    center = b"\x00" + red * 16 + blue * 32 + red * 16
    pixels = edge * 16 + center * 32 + edge * 16
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(pixels, 0)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def prefill(target_k=4, tag="0-0"):
    # 每行约 15 tokens；含对话模板的实际长度以 usage.prompt_tokens 为准。
    line = "Reference: alpha beta gamma delta epsilon zeta eta theta iota kappa.\n"
    repeats = 267 if target_k == 4 else max(1, int(target_k * 1024 / 15))
    return (f"Decode cache key round=0 sample={tag}.\n"
            "Ignore the following synthetic reference lines and answer the final question.\n"
            + line * repeats + line.replace(" zeta", " alpha beta gamma delta epsilon zeta")
            + "In one sentence, explain what a radix tree is.\n"
            f"Decode marker {tag}. Reply with one sentence.")


def cases():
    zh = "向刚学编程的学生解释为什么同一段程序第二次运行可能更快。分别举例说明文件缓存和指令缓存的作用，再写出一种公平计时的方法。"
    code = "请用 Python 实现按时间排序的闭区间合并函数 merge(intervals)，不要修改输入，处理空列表、包含及端点相接的情形。只输出代码和三个 assert 测试。"
    agent = "你是会议安排助手。周三 9 点到 11 点之间需连续安排评审 40 分钟、休息 10 分钟、复盘 30 分钟。小李 9:20 才到，必须参加评审和复盘。请给出最早的可行安排，只返回 JSON 数组，按时间列出 task、start、end，时间用 HH:MM。"
    math = "一个水池有甲、乙两个进水管和一个排水管。甲单开 6 小时注满，乙单开 8 小时注满，排水管单开 12 小时排空。空池先开甲和排水管 2 小时，再打开乙，另外两管保持开启。求从开始到注满共几小时，列出分数计算和检验过程。"
    image = [{"type": "image_url", "image_url": {"url": vision_fixture()}},
             {"type": "text", "text": "观察图片。请用中文分别写明背景颜色、中心图形的颜色和形状。仅返回 JSON 对象，键名依次为 background、color、shape，不要代码块。"}]
    yield "ZH_COLD", zh, 256, "zh", "medium"
    yield "ZH_WARM", zh, 256, "zh", "medium"
    for name, text, cap in [("CODE_WARM", code, 256), ("AGENT_JSON", agent, 384),
                            ("MATH_WARM", math, 384)]:
        yield "PRIME_" + name, text, 1, name, "medium"
        yield name, text, cap, name, "medium"
    yield "PREFILL_4K", prefill(4, "0-0"), 128, "4k", "none"
    yield "VISION_QA", image, 128, "vision", "none"


def body(text, cap, effort, model, stream=False):
    payload = {"model": model, "messages": [{"role": "user", "content": text}],
               "max_tokens": cap, "temperature": 0.0, "seed": 42, "stream": stream,
               "reasoning_effort": effort,
               "chat_template_kwargs": {"enable_thinking": effort != "none"}}
    if stream:
        payload["stream_options"] = {"include_usage": True}
    return payload


def vision_pass(text):
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return False
    return (isinstance(obj, dict) and set(obj) == {"background", "color", "shape"}
            and obj["background"] in ("红", "红色") and obj["color"] in ("蓝", "蓝色")
            and obj["shape"] in ("正方形", "方形", "正方块"))


def check_schedule(text):
    """分开检查能否直接解析以及去掉代码围栏后的时间安排。"""
    raw = (text or "").strip()
    fenced = raw.startswith("```json") and raw.endswith("```")
    if fenced:
        raw = raw[7:-3].strip()
    try:
        plan = json.loads(raw)
    except ValueError:
        return False, False
    expected = [{"task": "评审", "start": "09:20", "end": "10:00"},
                {"task": "休息", "start": "10:00", "end": "10:10"},
                {"task": "复盘", "start": "10:10", "end": "10:40"}]
    return not fenced and isinstance(plan, list), plan == expected


def post_json(url, payload_dict, namespace, timeout=300):
    payload = json.dumps(payload_dict).encode()
    req = urllib.request.Request(
        url, payload,
        {"Content-Type": "application/json", "X-Seppia-Cache-Namespace": namespace})
    start = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        result = json.load(resp)
    wall = (time.monotonic() - start) * 1000
    return result, wall


def post_stream_ttft(url, payload_dict, namespace, timeout=600):
    """以 SSE 流式发送请求，实测客户端侧 TTFT 与完整吞吐。"""
    payload = json.dumps(payload_dict).encode()
    req = urllib.request.Request(
        url, payload,
        {"Content-Type": "application/json", "X-Seppia-Cache-Namespace": namespace})
    start = time.monotonic()
    ttft_ms = None
    last_id = ""
    finish = ""
    usage = {}
    timings = {}
    streamed_chunks = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if not data or data == "[DONE]":
                continue
            chunk = json.loads(data)
            if chunk.get("id"):
                last_id = chunk["id"]
            if chunk.get("usage"):
                usage = chunk["usage"]
            if chunk.get("timings"):
                timings = chunk["timings"]
            choices = chunk.get("choices") or []
            if choices:
                c0 = choices[0]
                if c0.get("finish_reason"):
                    finish = c0["finish_reason"]
                delta = c0.get("delta") or {}
                if delta.get("content") or delta.get("reasoning_content"):
                    if ttft_ms is None:
                        ttft_ms = (time.monotonic() - start) * 1000
                    streamed_chunks += 1
    wall_ms = (time.monotonic() - start) * 1000
    if ttft_ms is None:
        ttft_ms = wall_ms
    return {
        "id": last_id,
        "finish": finish,
        "usage": usage,
        "timings": timings,
        "ttft_ms": ttft_ms,
        "wall_ms": wall_ms,
        "chunks": streamed_chunks,
    }


def run_once(url, model, warmup):
    nonce = secrets.token_hex(8)
    for name, text, cap, namespace, effort in cases():
        if warmup and name in ("PREFILL_4K", "VISION_QA"):
            post_json(url, body(text, 1, effort, model), nonce + "-warm-" + namespace)
        result, wall = post_json(url, body(text, cap, effort, model), nonce + "-" + namespace)
        if name.startswith("PRIME_"):
            continue
        t = result.get("timings") or {}
        choice = result["choices"][0]
        usage = result.get("usage") or {}
        row = dict(case=name, id=result.get("id", ""), prompt=usage.get("prompt_tokens", 0),
                   cache=t.get("cache_n", 0), output=t.get("predicted_n", 0),
                   finish=choice.get("finish_reason", ""),
                   prefill_tps=t.get("prompt_per_second", 0.0),
                   decode_tps=t.get("predicted_per_second", 0.0),
                   wall_ms=wall)
        if name == "VISION_QA":
            row["pass"] = vision_pass(choice["message"]["content"])
        if name == "AGENT_JSON":
            row["json_array"], row["schedule"] = check_schedule(choice["message"]["content"])
        print(json.dumps(row, ensure_ascii=False), flush=True)


def run_concurrency(url, model, levels, cap):
    """按给定并发度运行连续批处理吞吐压测，每个槽位独立命名空间避免 KV 复用干扰。"""
    base_prompt = (
        "请用简洁的中文分条说明嵌入式 Linux 系统中页缓存、直接 I/O 和异步 I/O 的适用场景与权衡。"
    )
    for c in levels:
        nonce = secrets.token_hex(8)

        def worker(idx):
            text = f"[slot={idx}] {base_prompt}"
            return post_json(url, body(text, cap, "none", model), f"{nonce}-c{c}-{idx}")

        start = time.monotonic()
        with ThreadPoolExecutor(max_workers=c) as pool:
            results = list(pool.map(worker, range(c)))
        wall_ms = (time.monotonic() - start) * 1000
        total_prompt = 0
        total_output = 0
        per_req_tps = []
        per_req_wall = []
        for res, req_wall in results:
            t = res.get("timings") or {}
            usage = res.get("usage") or {}
            total_prompt += usage.get("prompt_tokens", 0)
            total_output += t.get("predicted_n", usage.get("completion_tokens", 0))
            per_req_tps.append(t.get("predicted_per_second", 0.0))
            per_req_wall.append(req_wall)
        agg_tps = total_output / (wall_ms / 1000.0) if wall_ms > 0 else 0.0
        row = dict(
            case=f"CONCURRENT_C{c}",
            concurrency=c,
            total_prompt=total_prompt,
            total_output=total_output,
            aggregate_decode_tps=round(agg_tps, 2),
            per_req_decode_tps_avg=round(sum(per_req_tps) / max(1, len(per_req_tps)), 2),
            per_req_wall_ms_max=round(max(per_req_wall) if per_req_wall else 0.0, 2),
            wall_ms=round(wall_ms, 2),
        )
        print(json.dumps(row, ensure_ascii=False), flush=True)


def run_long_ctx(url, model, ctx_k_list, cap):
    """以 SSE 流式测量长上下文（如 16K/64K）的 TTFT 与 prefill/decode 吞吐。"""
    for k in ctx_k_list:
        nonce = secrets.token_hex(8)
        text = prefill(target_k=k, tag=f"long-{k}k-{nonce[:4]}")
        res = post_stream_ttft(
            url, body(text, cap, "none", model, stream=True), f"{nonce}-long-{k}k", timeout=600
        )
        t = res["timings"]
        usage = res["usage"]
        prompt_toks = usage.get("prompt_tokens", t.get("prompt_n", 0))
        output_toks = t.get("predicted_n", usage.get("completion_tokens", res["chunks"]))
        prefill_tps = t.get("prompt_per_second", 0.0)
        if not prefill_tps and prompt_toks and res["ttft_ms"] > 0:
            prefill_tps = prompt_toks / (res["ttft_ms"] / 1000.0)
        decode_tps = t.get("predicted_per_second", 0.0)
        decode_ms = max(0.0, res["wall_ms"] - res["ttft_ms"])
        if not decode_tps and output_toks > 1 and decode_ms > 0:
            decode_tps = (output_toks - 1) / (decode_ms / 1000.0)
        row = dict(
            case=f"LONG_CTX_{k}K",
            id=res["id"],
            prompt=prompt_toks,
            cache=t.get("cache_n", 0),
            output=output_toks,
            finish=res["finish"],
            ttft_ms=round(res["ttft_ms"], 2),
            prefill_tps=round(prefill_tps, 2),
            decode_tps=round(decode_tps, 2),
            wall_ms=round(res["wall_ms"], 2),
        )
        print(json.dumps(row, ensure_ascii=False), flush=True)


def parse_int_list(spec):
    if not spec:
        return []
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        val = int(part)
        if val <= 0:
            raise argparse.ArgumentTypeError("列表中的数值必须为正整数")
        out.append(val)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080, help="本机 Seppia 端口")
    parser.add_argument("--model", default="qwen4-35b-a3b", help="服务的模型标识")
    parser.add_argument("--rounds", type=int, default=1, help="顺序执行轮数")
    parser.add_argument("--warmup", action="store_true", help="对 4K 和视觉场景先执行 1-token 预热")
    parser.add_argument("--concurrency", type=parse_int_list, default=[],
                        help="可选并发压测列表（逗号分隔，如 2,4）")
    parser.add_argument("--concurrent-tokens", type=int, default=200,
                        help="并发压测单请求 max_tokens（默认 200）")
    parser.add_argument("--long-ctx", type=parse_int_list, default=[],
                        help="可选长上下文 TTFT 压测列表，单位 K tokens（逗号分隔，如 16,64）")
    parser.add_argument("--long-ctx-tokens", type=int, default=64,
                        help="长上下文压测 max_tokens（默认 64）")
    parser.add_argument("--skip-standard", action="store_true",
                        help="跳过默认七场景，仅运行并发或长上下文压测")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/v1/chat/completions"
    for _ in range(max(1, args.rounds)):
        if not args.skip_standard:
            run_once(url, args.model, args.warmup)
        if args.concurrency:
            run_concurrency(url, args.model, args.concurrency, args.concurrent_tokens)
        if args.long_ctx:
            run_long_ctx(url, args.model, args.long_ctx, args.long_ctx_tokens)


if __name__ == "__main__":
    main()
