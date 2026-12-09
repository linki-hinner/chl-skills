#!/usr/bin/env python3
"""按会话导出 SIWX 解密产物为 Markdown + JSON。

用法：
  python export_selected.py --account <WXID> --chat <CHAT_ID> --display 会话A
  python export_selected.py --account <WXID> --chat <CHAT_ID> --format markdown json --out <DIR>

前提：已经用 SIWX 提取密钥并解密到 <PROJECT>/data/decrypted/<WXID>。
"""
import argparse
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=r"F:\agent-workbench\Workbench\projects\wechat-export")
    ap.add_argument("--siwx", default=None, help="SIWX 源码目录；默认 <project>\\SIWX-5.4.1")
    ap.add_argument("--account", required=True, help="账号 wxid")
    ap.add_argument("--chat", required=True, help="会话 username（如 xxxx@chatroom）")
    ap.add_argument("--display", default="", help="导出文件名里的显示名")
    ap.add_argument("--format", nargs="+", default=["markdown", "json"],
                    choices=["markdown", "json", "txt", "csv", "html", "toml", "sqlite", "xlsx"])
    ap.add_argument("--out", default=None, help="导出根目录；默认 <project>\\data\\exports")
    ap.add_argument("--media", action="store_true", help="导出图片/文件（默认不导）")
    ap.add_argument("--voice", action="store_true", help="导出语音（默认不导）")
    ap.add_argument("--avatars", action="store_true", help="导出头像（默认不导）")
    args = ap.parse_args()

    project = Path(args.project).resolve()
    siwx = Path(args.siwx).resolve() if args.siwx else project / "SIWX-5.4.1"
    acc_out = siwx / "output" / args.account
    export_root = Path(args.out).resolve() if args.out else project / "data" / "exports"

    if not (siwx / "siwx").is_dir():
        print(f"error: 找不到 SIWX 源码: {siwx}", file=sys.stderr)
        return 2
    if not acc_out.is_dir():
        print(f"error: 找不到解密产物: {acc_out}", file=sys.stderr)
        return 2

    sys.path.insert(0, str(siwx))
    from siwx.exporter import run_export  # noqa: E402

    result = run_export(
        acc_out_dir=acc_out,
        account=args.account,
        chat=args.chat,
        display=args.display,
        fmt=args.format,
        want_messages=True,
        want_media=args.media,
        want_voice=args.voice,
        want_avatars=args.avatars,
        export_root=export_root,
        pack="none",
        progress=lambda pct, msg: print(f"[{pct:3d}%] {msg}"),
    )

    print("RESULT:")
    for k, v in result.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
