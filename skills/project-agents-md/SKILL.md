---
name: project-agents-md
description: 在 D:\project 或其任何子项目里工作前，先定位并阅读 AGENTS.md（根目录项目地图 + 子项目规则），再按路由进入正确目录。适用于黄金/行情/A股/美股/回撤/建仓、PDF/OCR/文档解析、微信/飞书/机器人、延迟测试、skill 开发、代码或数据分析等任务；也适用于用户提到 project、D:\project、AGENTS.md、agent.md、项目地图、路由、先看规则。即使不确定属于哪个项目，也先执行本 skill。
---

# Project AGENTS.md First

## 何时使用

- 用户要求在 `D:\project` 或它的任意子目录里做事；
- 用户问「这个项目怎么……」「去哪个项目……」「在项目里……」；
- 任务涉及黄金/行情、A股/美股、PDF/OCR、微信机器人、延迟测试、skill 开发等本项目已有领域；
- 用户提到 `AGENTS.md`、`agent.md`、项目地图、路由、先看规则；
- 你不确定该读哪个项目的说明。

## 核心规则

1. **先读规则，再动手。** 不要一上来就全盘搜索或直接改代码。
2. `D:\project\AGENTS.md` 是**根目录项目地图 / 路由表**，必须读。
3. 任务落在某个子项目时，再读该子项目的 `AGENTS.md`（例如 `chl-skills\AGENTS.md`）。**子项目规则在该子项目内优先于根目录通用规则。**
4. 不要假设所有 agent 都会自动加载 `AGENTS.md`；本 skill 就是补这个动作。
5. 找不到 `AGENTS.md` 时，明确说明，再按现有信息继续。

## 步骤

### 1. 定位 AGENTS.md

优先运行本 skill 自带的脚本（从当前目录向上查找，并补上项目根目录）。先按实际安装位置找到 skill 目录：

```powershell
$skillDir = "$env:USERPROFILE\.config\opencode\skills\project-agents-md"
if (-not (Test-Path $skillDir)) {
    $skillDir = "$env:USERPROFILE\.claude\skills\project-agents-md"
}
powershell -ExecutionPolicy Bypass -File "$skillDir\scripts\find-agents-md.ps1"
```

如果脚本不可用，直接执行内联命令：

```powershell
$dir = (Get-Location).Path
while ($dir) {
    $f = Join-Path $dir "AGENTS.md"
    if (Test-Path $f) { Write-Output $f }
    if ($dir -eq "D:\project") { break }
    $dir = Split-Path $dir -Parent
}
```

还要检查**路由后的目标子项目目录**下是否有 `AGENTS.md`。

如果没有任何 `AGENTS.md`，退而检查：

- `CLAUDE.md`
- `.cursorrules`
- `.github/copilot-instructions.md`

### 2. 读规则

- 先读 `D:\project\AGENTS.md`；
- 再读最近的子项目 `AGENTS.md`；
- 重点提取：**路由表、数据/脚本约定、禁止事项、输出要求**。

### 3. 路由

根据根 `AGENTS.md` 的路由表确定目标项目。常见对应：

| 任务 | 目标 |
|---|---|
| 黄金、行情、A股/美股、宏观、回撤、建仓、仓位 | `market_data` |
| 写/改自定义 skill、skill 模板、打包/同步 | `chl-skills` |
| PDF、OCR、文档解析 | `mineru`（应用）/ `PaddleOCR-VL`（模型） |
| 微信、飞书、钉钉、机器人、大模型接入 | `chatgpt-on-wechat` |
| 延迟、aimbot、采集卡、kmboxnet | `latency_test` |
| PyTorch 示例 | `examples` |
| agent/skill 参考实现、command、hook、插件 | `everything-claude-code` |
| 新闻、舆情 | `data/signal_flux.db` + 对应 skill |

以根 `AGENTS.md` 的实际内容为准；上面的表只是快速提示。

### 4. 执行

- 进入目标项目，读该项目的 `README.md` / `AGENTS.md`；
- 按其中约定的脚本、数据路径、口径和禁止事项执行；
- 在第一次回复开头用一句话说明：
  `已读取：<AGENTS.md 路径>；路由：<目标项目>`

### 5. 冲突处理

优先级从高到低：

1. 系统 / 开发者指令；
2. 用户当前明确指令；
3. 子项目 `AGENTS.md`（仅限该子项目内部）；
4. 根目录 `AGENTS.md`；
5. 项目 `README.md` / 其他文档。

发现冲突时**说明差异**，不要静默选一个。

## 输出要求

- 开头一行：`已读取：<路径>；路由：<项目>`；
- 后续按目标项目的规范回答；
- 不要为了“证明读过规则”而大段复制 `AGENTS.md` 原文；
- 如果规则导致你不能按用户原话执行，先说明原因，再给替代方案。

## 注意

- 不要编辑 `AGENTS.md`，除非用户明确要求。
- 不要把 `everything-claude-code\AGENTS.md` 当成全局规则；它只在该子项目内生效。
- 不要在 `D:\project` 根目录跑 `git`（根目录不是仓库）。
- 规则文件只是路由和约定，不能替代实际读代码、读数据、跑脚本。

## 示例

用户：「怎样看黄金？」

1. 读 `D:\project\AGENTS.md`；
2. 路由到 `market_data`；
3. 读 `market_data\README.md`、`notes\2026-11-19_gold.md`、`notes\2026-11-22_entry_plan.md`；
4. 检查 `data\` 数据截止日期，必要时跑 `scan_gold.py`、`scan_gold_positioning.py`、`scan_macro.py`；
5. 按「价格位置 / 筹码与资金流 / 宏观对手盘 / 结论与条件式计划」输出，并标注数据日期。
