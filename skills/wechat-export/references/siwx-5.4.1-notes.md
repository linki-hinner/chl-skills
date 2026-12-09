# SIWX 5.4.1 本机实测笔记

> 实测日期：2026-12-08。仅记录工具行为与结构，不含真实账号/聊天内容。

## 环境

- Windows 10.0.26300 x64
- 微信 `Weixin.exe 4.2.0.53`（数据目录 `Documents\xwechat_files`）
- SIWX `5.4.1`（源码运行）
- Python 3.10.11，venv 在 `SIWX-5.4.1\.venv`
- 依赖：`pycryptodome`、`flask`、`psutil`、`openpyxl`、`rich`、`zstandard`、`pilk`

## 实测结果

| 步骤 | 结果 |
|---|---|
| `keys extract --json` | 22/22 个 salt 通过 HMAC 校验，31ms，`strategy: 缓存`，未用管理员 |
| `decrypt` | 22/22 个库成功，约 0.9–1.1s |
| 会话 | 294 个；有消息 204 个；67,221 条 |
| 导出 | 单个 626 条会话：Markdown+JSON 约 1.4s；单 68 条会话约 1.5s |

密钥来自本机缓存/MMKV 策略链，未触发调试器。SIWX 5.3.1 在 4.2.0.53 上取 key 失败（issue #49），5.4.0 起修复。

## 目录约定

```
<PROJECT>/
├── data/decrypted/<WXID>/          # 22 个明文库（唯一副本）
├── data/exports/<批次>/            # Markdown + JSON + manifest.json
├── data/analysis/                  # 统计 JSON
├── data/sessions/                  # 会话清单与计数
├── SIWX-5.4.1/output -> ../../data/decrypted
├── SIWX-5.4.1/exports -> ../../data/exports
└── scripts/
```

`output` / `exports` 是 Windows junction。`SIWX_ROOT` 未设置时，`paths.out_root()` 取 `run.py` 所在目录的 `output`。

## 常用命令

```powershell
$PROJECT = "F:\agent-workbench\Workbench\projects\wechat-export"
$SIWX = "$PROJECT\SIWX-5.4.1"
$VENV = "$SIWX\.venv"
$DB_DIR = "$env:USERPROFILE\Documents\xwechat_files\<账号目录>\db_storage"

& "$VENV\Scripts\python.exe" "$SIWX\run.py" doctor
& "$VENV\Scripts\python.exe" "$SIWX\run.py" keys extract --db-dir $DB_DIR --json
& "$VENV\Scripts\python.exe" "$SIWX\run.py" decrypt --db-dir $DB_DIR --out "$PROJECT\data\decrypted"
& "$VENV\Scripts\python.exe" "$SIWX\run.py" serve --no-open --port 8787
```

`keys extract --json` 只输出报告（salt、库、`verified`、`strategy`、`key_masked`），不输出完整密钥。

## Web API

| 端点 | 用途 |
|---|---|
| `GET /api/status` | 微信进程、账号、db_count、keys_cached、stored_salts |
| `GET /api/chat/accounts` | 账号与会话数 |
| `GET /api/chat/sessions?account=<WXID>` | 会话列表；`msg_count` 可能为 null |
| `GET /api/chat/messages?account=&chat=&before=&limit=` | 分页消息，limit 最大 300 |
| `POST /api/run` | `mode=keys/decrypt/auto/sync/export`，`export_opts` 传导出参数 |
| `GET /api/job` | 当前任务状态与日志 |
| `GET /api/export/formats` | 支持的格式 |
| `GET /api/export/list` | 已导出文件 |
| `GET /api/stats/overview?account=` | 统计概览 |

`mode=export` 的 `export_opts` 关键字段：`account`、`chat`、`display`、`format`、`start`、`end`、`messages`、`media`、`voice`、`avatars`、`pack`。

## 解密库结构（4.2）

- 每个模块一个目录：`contact/`、`message/`、`session/`、`sns/` 等。
- `message/message_0.db`、`message_1.db` 按会话分片；`message_fts.db` 是 FTS。
- 每个会话的消息表名：`Msg_` + `md5(username).hexdigest()`。
- `Name2Id` 表保存 username 映射；`TimeStamp` 只有一行时间戳。
- `message_resource.db` 存消息与媒体资源的关联。
- 统计按 username 聚合时，注意同一会话可能跨分片/迁移出现多行。

## Python 导出入口

```python
from pathlib import Path
from siwx.exporter import run_export

run_export(
    acc_out_dir=Path(r"<PROJECT>\data\decrypted\<WXID>"),
    account="<WXID>",
    chat="<CHATROOM_ID>",
    display="会话A",
    fmt=["markdown", "json"],
    want_messages=True,
    want_media=False,
    want_voice=False,
    want_avatars=False,
    export_root=Path(r"<PROJECT>\data\exports"),
    pack="none",
)
```

`run_export_multi(..., chats=[{"chat": ..., "display": ...}], fmt=[...])` 可批量；每个会话独立子目录。

## 导出产物

- Markdown：按日期分组，`**发送者** \`HH:MM:SS\`：内容`。
- JSON：`exportInfo` + `session` + `messages[]`；消息字段含 `localType`、`typeName`、`createTime`、`senderDisplayName`、`content`、`quote`、`link`、`record`。
- `manifest.json`：`collected_count`、`written_count`、`truncated`、`parse.type_counts`。对账标准：`collected_count == written_count`，`truncated` 为 0。

## 辅助脚本

| 脚本 | 用途 |
|---|---|
| `scripts/export_selected.py` | 按 chat/display 导出 Markdown+JSON |
| `scripts/count_sessions.py` | 按 `Msg_*` 统计每个会话消息数 |
| `scripts/aggregate_sessions.py` | 按 username 聚合，输出 `session_counts_agg.json` |
| `scripts/analyze_export.py` | 发送者/日期/类型/关键词统计 |

## 参考链接

- SIWX：https://github.com/ImUpXuu/SIWX
- 发布：https://github.com/ImUpXuu/SIWX/releases
- 4.2 修复记录：v5.4.0 release notes（issue #49）
- 旧工具状态：chatlog/PyWxDump 已删库；WeChatMsg 停更；chatlog-keeper 仍维护但 4.2 未验证
