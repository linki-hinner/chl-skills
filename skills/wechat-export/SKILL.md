---
name: wechat-export
description: 从本机 Windows 微信 4.x 导出聊天记录并交给 agent 分析：SIWX 5.4.x 取密钥/解密、Markdown/JSON 导出、按会话筛选、统计与检索、4.2 兼容与 EDR/隐私边界。用户提到导出微信聊天记录、解密微信数据库、聊天记录给 AI/agent 分析、微信 4.2 取密钥、SIWX/chatlog/留痕/PyWxDump、聊天记录总结时使用。
---

# wechat-export

把**本人**本机 Windows 微信 4.x 的聊天记录变成 agent 可读的 Markdown/JSON，并保证取密钥、解密、导出、清理都可复现。

## 红线（先读）

- 只处理**本人账号、本人设备**的数据；开始前向用户确认范围（全部会话 / 指定会话 / 时间范围）。
- 全程本地。聊天正文、密钥、解密库不得上传网盘、提交仓库、发邮件或贴到公开 issue。
- 真实 wxid、手机号、群名、聊天正文不能写进 skill、README、commit、示例。示例一律用 `wxid_example_01`、`<CHATROOM_ID>`、`会话A`。
- 工作机可能有奇安信天擎（`TQDefender` / `TQClient`）。只读扫描被拦截时停止并说明，不要尝试绕过 EDR，不要注入、不要调试器、不要改微信。
- 明文数据只放在工作区的 `data/` 下；删除/移动在线唯一副本前必须让用户确认。

## 决策树

| 需求 | 做法 |
|---|---|
| 只想换机/备份 | 微信自带“聊天记录迁移与备份”即可；产物仍是加密库，不能直接分析 |
| 要 agent 读聊天正文 | 读本地 SQLCipher 4 库 → 取账号密钥 → 解密 → 导出 JSON/Markdown |
| 只要几个会话 | 解密后按会话导出，默认不导图片/语音/视频 |
| 要长期查询/问答 | 导出 SQLite/FTS，或接 SIWX MCP，而不是每次把全文塞给模型 |
| 不能动工作机 | 在个人电脑执行同一流程；不要把账号数据带到工作机 |

## 0. 前置检查

```powershell
# 微信版本与安装路径
(Get-Item "C:\Program Files\Tencent\Weixin\Weixin.exe").VersionInfo |
  Select-Object FileVersion, ProductVersion, CompanyName

# 数据目录（4.x 通常是 Documents\xwechat_files）
Get-ChildItem "$env:USERPROFILE\Documents\xwechat_files" -Force |
  Select-Object Name, LastWriteTime

# 进程与 EDR
Get-Process Weixin -ErrorAction SilentlyContinue | Select-Object Id, Path
Get-Process | Where-Object { $_.ProcessName -match 'TQ|QAX|Defender' } |
  Select-Object ProcessName, Id
```

完成标准：记录微信版本、`db_storage` 路径、账号目录、是否登录、是否有 EDR。首次运行必须让用户确认“只处理本人数据”。

## 1. 选工具（2026-12 现状）

| 工具 | 微信 4.2 | 适合 | 备注 |
|---|---|---|---|
| **SIWX 5.4.x** | ✅ Windows 已验证（5.4.0 起） | CLI + Web + MCP、Markdown/JSON/SQLite | **首选**；5.3.1 在 4.2.0.53 取不到 key |
| WeChatDataAnalysis 2.10.x | 需实测 | GUI、Excel、年报 | 功能全；Windows 4.2 兼容性先小样本验证 |
| WeFlow 1.4.x | 有 4.2 取 key 超时 issue | GUI、年报 | 不优先；先看 issue 是否已修 |
| chatlog-keeper 0.3.x | 4.1.x 已测，4.2 未测 | CLI、JSON/HTML | 新版要调试器，风险更高 |
| chatlog / PyWxDump / WeChatMsg | ❌ | 旧 3.x/4.0 | 已删库/停更，不要用于 4.2 |

当前本机实现：`F:\agent-workbench\Workbench\projects\wechat-export\SIWX-5.4.1`（源码 + `.venv`），数据在 `...\wechat-export\data\`。

## 2. 安装与自检

```powershell
$PROJECT = "F:\agent-workbench\Workbench\projects\wechat-export"
$SIWX = "$PROJECT\SIWX-5.4.1"
$VENV = "$SIWX\.venv"

# 源码下载（github.com 直连失败时，codeload 往往可用）
curl.exe -L --max-time 180 `
  "https://codeload.github.com/ImUpXuu/SIWX/tar.gz/refs/tags/v5.4.1" `
  -o "$PROJECT\SIWX-5.4.1.tar.gz"
tar.exe -xzf "$PROJECT\SIWX-5.4.1.tar.gz" -C $PROJECT

python -m venv $VENV
& "$VENV\Scripts\python.exe" -m pip install -r "$SIWX\requirements.txt"
& "$VENV\Scripts\python.exe" "$SIWX\run.py" doctor
```

完成标准：`doctor` 打印版本、数据目录、输出目录、密钥库条数，无缺依赖。

## 3. 取密钥

```powershell
$DB_DIR = "$env:USERPROFILE\Documents\xwechat_files\<账号目录>\db_storage"
& "$VENV\Scripts\python.exe" "$SIWX\run.py" keys extract --db-dir $DB_DIR --json
```

- 成功判据：每个账号 `verified == total_salts`（如 22/22）。
- `strategy: 缓存` 表示从本机 MMKV/上次密钥库拿到；4.2 上无需管理员也可能成功。
- 失败时先确认 SIWX ≥ 5.4.0；看 `--json` 的 `verified`、日志里的 `[cipher]`；不要退回旧 chatlog。
- 如果报 `process_access_denied`，不要自行提权/注入；先问用户是否接受只读扫描或换个人电脑。

## 4. 解密

```powershell
& "$VENV\Scripts\python.exe" "$SIWX\run.py" decrypt `
  --db-dir $DB_DIR --out "$PROJECT\data\decrypted"
```

- 成功判据：数据库数量与 `keys extract` 的 `db_count` 一致；`message_0.db`/`message_1.db` 等可读。
- SIWX 的 Web 控制台默认读 `<SIWX>\output`。两种做法二选一：
  1. CLI 显式 `--out` 到 `data\decrypted`，再让 `<SIWX>\output` 成为指向它的目录联接（本机已这样做）；
  2. 直接用默认输出，但把 `data\decrypted` 作为唯一归档，别留两份明文。
- 目录联接（Windows，无需管理员）：

```powershell
cmd /c mklink /J "$SIWX\output" "$PROJECT\data\decrypted"
cmd /c mklink /J "$SIWX\exports" "$PROJECT\data\exports"
```

## 5. 会话清单

```powershell
& "$VENV\Scripts\python.exe" "$SIWX\run.py" serve --no-open --port 8787
curl.exe -s "http://127.0.0.1:8787/api/chat/sessions?account=<WXID>"
```

- `/api/chat/sessions` 的 `msg_count` 可能是 `null`；需要精确计数时，按会话表名 = `"Msg_" + md5(username).hexdigest()`，跨 `message_*.db` 统计 `count(*)`。
- 同一 username 可能跨分片/迁移出现多条，按 username 聚合后再排序。
- 会话清单只保存“名称 + 计数 + 时间范围”，不要把正文写进索引。

## 6. 导出

优先用 Python 直接调 `run_export`，避免 Web UI 的一次只能一个会话：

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

完成标准：

- `manifest.json` 的 `collected_count == written_count`，`truncated` 两项都为 0。
- 默认只导文本；图片/语音/视频会显著增大体积，且更容易泄露隐私，需用户明确要求。
- 导出后立刻把 `manifest.json` 和源会话 ID 记在 `data/exports/<批次>/`，方便回溯。

## 7. 交给 agent 分析

推荐输入：每个会话一个 `.md`（人读/检索）+ 一个 `.json`（结构化统计/工具消费）。

分析顺序：

1. 统计：消息数、日期范围、发送者 Top、类型分布、按天活跃度。
2. 结构化：`messages[]` 的 `localType` / `typeName` / `createTime` / `senderDisplayName` / `content` / `quote` / `link` / `record`。
3. 主题：按日期分段读 Markdown，先出时间线，再抽“决策 / 待办 / 风险 / 负责人”。
4. 检索：需要反复问时建 SQLite FTS 或直接用 SIWX MCP；不要把 60 万字全文一次塞进上下文。
5. 数据边界：给云端模型前确认用户接受；需要时先脱敏人名、手机号、群名。

## 8. 清理

```powershell
# 停掉本地 Web 控制台
$p = (Get-NetTCPConnection -LocalPort 8787 -State Listen -ErrorAction SilentlyContinue).OwningProcess
if ($p) { Stop-Process -Id $p -Force }
```

- `data/decrypted/`、`data/exports/` 是明文；删除前逐项确认。
- 密钥库在 `%LOCALAPPDATA%\stories-in-wx\keystore.bin`（DPAPI），按凭据保管。
- 重复副本先移到 `Workbench\archive\`，不要直接删；确认唯一副本后再清。

## 常见坑

| 现象 | 原因 / 处理 |
|---|---|
| 4.2.0.53 取 key 0/N | SIWX 5.3.1 不支持；换 5.4.0+，看 `[cipher]` 日志 |
| Web UI 看不到解密数据 | CLI `--out` 到了别处；做目录联接或用默认输出 |
| 会话 `msg_count` 是 null | 轻量会话列表不统计；按 `Msg_<md5>` 跨分片数 |
| 中文在 PowerShell 乱码 | 控制台编码问题；读文件用 Python/UTF-8，不要用 `Select-String` 输出判断内容 |
| GitHub 下载失败 | `github.com` 直连可能不通；用 `codeload.github.com` 源码，或 API asset（有速率限制） |
| 代理端口不是 7890 | 本机 Clash Verge 配置可能是 7897；先看 `mixed-port`，不要硬编码 |
| 天擎拦截 | 只读扫描也可能被拦；停止并说明，换个人电脑，不要绕过 |
| 明文库两份 | 选一个 `data/decrypted` 做唯一副本，另一个移 `archive/`，别长期双份 |

## 验收清单

- [ ] 记录了微信版本、数据目录、账号目录、EDR 状态
- [ ] `keys extract` 的 `verified == total_salts`
- [ ] 解密库数量与 `db_count` 一致
- [ ] 会话数、总消息数、导出会话数有明确数字
- [ ] 导出 `manifest.json` 对账通过，默认无媒体
- [ ] 明文数据只在 `data/`，没有进入 skill/README/仓库
- [ ] 本地服务已停止；清理动作已获用户确认

## 参考

- `references/siwx-5.4.1-notes.md`：本机实测命令、API、库结构、脚本入口
- `references/privacy-and-risk.md`：法律/账号/EDR/数据边界
- `scripts/export_selected.py`：按会话导出 Markdown+JSON 的通用脚本
- `scripts/summarize_export.py`：会话统计与关键词摘要
