#!/usr/bin/env python3
"""在本机已启动的 Seppia 实例上顺序执行一轮七场景基准。仅使用标准库。"""

import argparse
import base64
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


def prefill():
    # 含对话模板的实际长度以 usage.prompt_tokens 为准。
    line = "Reference: alpha beta gamma delta epsilon zeta eta theta iota kappa.\n"
    return ("Decode cache key round=0 sample=0.\n"
            "Ignore the following synthetic reference lines and answer the final question.\n"
            + line * 267 + line.replace(" zeta", " alpha beta gamma delta epsilon zeta")
            + "In one sentence, explain what a radix tree is.\n"
            "Decode marker 0-0. Reply with one sentence.")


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
    yield "PREFILL_4K", prefill(), 128, "4k", "none"
    yield "VISION_QA", image, 128, "vision", "none"


def body(text, cap, effort, model):
    return {"model": model, "messages": [{"role": "user", "content": text}],
            "max_tokens": cap, "temperature": 0.0, "seed": 42, "stream": False,
            "reasoning_effort": effort,
            "chat_template_kwargs": {"enable_thinking": effort != "none"}}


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080, help="本机 Seppia 端口")
    parser.add_argument("--model", default="qwen4-35b-a3b", help="服务的模型标识")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/v1/chat/completions"
    nonce = secrets.token_hex(8)
    for name, text, cap, namespace, effort in cases():
        payload = json.dumps(body(text, cap, effort, args.model)).encode()
        req = urllib.request.Request(url, payload, {"Content-Type": "application/json",
                                     "X-Seppia-Cache-Namespace": nonce + "-" + namespace})
        start = time.monotonic()
        with urllib.request.urlopen(req, timeout=300) as resp:
            result = json.load(resp)
        wall = (time.monotonic() - start) * 1000
        if name.startswith("PRIME_"):
            continue
        t = result["timings"]
        choice = result["choices"][0]
        row = dict(case=name, id=result["id"], prompt=result["usage"]["prompt_tokens"],
                   cache=t["cache_n"], output=t["predicted_n"], finish=choice["finish_reason"],
                   prefill_tps=t["prompt_per_second"], decode_tps=t["predicted_per_second"],
                   wall_ms=wall)
        if name == "VISION_QA":
            row["pass"] = vision_pass(choice["message"]["content"])
        if name == "AGENT_JSON":
            row["json_array"], row["schedule"] = check_schedule(choice["message"]["content"])
        print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
