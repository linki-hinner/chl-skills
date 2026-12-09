#!/usr/bin/env python3
"""统计 SIWX 导出的单个会话 JSON。

用法：
  python summarize_export.py <export.json> [--out stats.json] [--keywords]

不依赖 jieba；加 --keywords 且本机装了 jieba 时才输出关键词。
"""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

STOP = set("""
的 了 是 我 你 他 她 它 我们 你们 他们 这个 那个 这 那 就 都 也 还 又 和 与 及 或 但是 但 然后 因为 所以 如果 可以 可能 应该 需要 一个 一下 现在 今天 明天 昨天 这边 那边 大家 老师 同学 好的 收到 谢谢 麻烦 请问 两个 三个 进行 已经 没有 不是 就是 什么 怎么 为什么 这样 那样 咱们 自己 东西 时候 问题 情况 目前 后续 相关 工作 支持 确认 看看 看一下 辛苦 感谢 哈 啊 吧 呢 吗 嘛 哦 嗯 呀 啦 着 过 地 得 很 更 最 再 才 只 被 把 给 对 从 到 在 有 无 不 没 要 会 能 想 说 做 去 来 上 下 里 外 前 后 中 内 等 各 每 些 个 位 次 条 张 份 年 月 日 点 分 秒
""".split())
BAD = re.compile(r"^(https?://|www\.|\[|\d+$|[\W_]+$)")


def clean(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("json_file")
    ap.add_argument("--out", default=None)
    ap.add_argument("--keywords", action="store_true")
    args = ap.parse_args()

    data = json.load(open(args.json_file, encoding="utf-8"))
    messages = data.get("messages", [])
    session = data.get("session", {})

    senders = Counter()
    days = Counter()
    types = Counter()
    texts = []
    for m in messages:
        senders[m.get("senderDisplayName") or m.get("senderUsername") or "?"] += 1
        ts = m.get("createTime")
        if ts:
            days[datetime.fromtimestamp(ts).strftime("%Y-%m-%d")] += 1
        types[m.get("typeName") or str(m.get("localType"))] += 1
        if m.get("localType") == 1:
            c = clean(m.get("content"))
            if c:
                texts.append(c)

    out = {
        "display": session.get("displayName") or session.get("nickname"),
        "chat": session.get("wxid"),
        "message_count": len(messages),
        "text_messages": len(texts),
        "text_chars": sum(len(t) for t in texts),
        "first": datetime.fromtimestamp(session["firstTimestamp"]).isoformat(sep=" ") if session.get("firstTimestamp") else None,
        "last": datetime.fromtimestamp(session["lastTimestamp"]).isoformat(sep=" ") if session.get("lastTimestamp") else None,
        "types": types.most_common(),
        "senders": senders.most_common(30),
        "days": sorted(days.items()),
    }

    if args.keywords:
        try:
            import jieba
            words = []
            for w in jieba.cut("\n".join(texts)):
                w = w.strip()
                if len(w) >= 2 and w not in STOP and not BAD.match(w):
                    words.append(w)
            out["keywords"] = Counter(words).most_common(40)
        except ImportError:
            out["keywords_error"] = "jieba not installed"

    text = json.dumps(out, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"saved: {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
