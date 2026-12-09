# chl-skills — 自定义 Skill 仓库

这是 `D:\project` 下所有**自定义 skill** 的唯一事实来源（single source of truth）。

> 远程仓库：`https://github.com/linki-hinner/chl-skills.git`（SSH：`git@github.com:linki-hinner/chl-skills.git`，分支 `main`）。
> 当前是**私有仓库**；cc-switch 若无法直接拉取私有仓库，改用 ZIP 方式（见 `docs/cc-switch-sync.md`）。

- 以后新增、修改、优化 skill，**都在这个仓库里做**。
- `~/.claude/skills`、`~/.config/opencode/skills`、`~/.cc-switch/skills` 只作为分发目标，不直接编辑。
- 分发/同步交给 **cc-switch**：可以从 GitHub 仓库安装并检测更新，也可以打 ZIP 后从本地安装。

---

## 目录结构

```
chl-skills/
├── README.md                 # 本文件
├── AGENTS.md                 # Agent 工作规则（写/改 skill 前必读）
├── .gitignore
├── skills/                   # 所有自定义 skill，一个目录一个 skill
│   └── <skill-name>/
│       ├── SKILL.md          # 必需：frontmatter + 指令
│       ├── scripts/          # 可选：确定性脚本
│       └── references/       # 可选：参考资料
├── templates/
│   └── SKILL.md              # 新建 skill 的模板
├── scripts/
│   ├── new-skill.ps1         # 生成新 skill 骨架
│   ├── validate.ps1          # 校验所有 skill
│   ├── package.ps1           # 打包成 cc-switch 可导入的 ZIP
│   ├── link.ps1              # 本地开发：挂到 OpenCode / Claude 目录
│   └── unlink.ps1            # 移除本地开发用的 junction
├── docs/
│   └── cc-switch-sync.md     # cc-switch 同步流程
└── dist/                     # ZIP 产物（已 gitignore）
```

---

## 已收录 skill

| skill | 用途 |
|---|---|
| `agent-team` | 原型优先的两阶段交付流水线：原型切片验证 → 三角色交付（文档链、编码/测试 agent、门禁、双轴审查、验收） |
| `adversarial-testing` | 以发现尽可能多 Bug 为目标的对抗性测试（端到端/集成/接口/单元） |
| `background-task-watch` | 小时级后台长任务定时看守：cron 整点检查、四分支判断、完成即自删 |
| `commit-rules` | miaoyi 系列仓库的提交与推送规则 |
| `multi-agent-workflow` | `agent-team` 的兼容别名 |
| `mumu-emulator` | 网易 MuMu 模拟器的命令行自动化（多开、adb、截图、改机、抓包） |
| `project-agents-md` | 写入前先定位项目 AGENTS.md / CLAUDE.md 的前置检查 |
| `user-acceptance` | 自动化测试通过后的渐进式用户验收包 |
| `verify-gate` | 交付前的机械验证门禁（测试凭据、构建、双轴审查） |
| `web-mic-audio-injection` | 给浏览器 Web 应用注入假麦克风音频，验证语音链路 |
| `wechat-export` | 本机 Windows 微信 4.x 聊天记录导出与 agent 分析（SIWX） |
| `workbench-nav` | 本机工作台开工前的导航与红线 |

---

## 快速开始

在 PowerShell 中执行：

```powershell
cd D:\project\chl-skills

# 1. 新建 skill（名称用小写 + 连字符）
powershell -ExecutionPolicy Bypass -File .\scripts\new-skill.ps1 `
  -Name gold-weekly-review `
  -Description "黄金周度复盘：汇总价格、实际利率、COT、GLD 与全球 ETF 流向，输出条件式计划。触发词：黄金复盘、周度黄金。"

# 2. 编辑 skills\gold-weekly-review\SKILL.md，按需加 scripts/ references/

# 3. 校验
powershell -ExecutionPolicy Bypass -File .\scripts\validate.ps1

# 4. 打包（给 cc-switch 从 ZIP 安装）
powershell -ExecutionPolicy Bypass -File .\scripts\package.ps1

# 可选：本地开发时挂到 OpenCode，改完立即生效
powershell -ExecutionPolicy Bypass -File .\scripts\link.ps1 -Target opencode

# 开发结束，移除 junction（不会删除仓库内容）
powershell -ExecutionPolicy Bypass -File .\scripts\unlink.ps1 -Target opencode
```

---

## SKILL.md 规范

```markdown
---
name: skill-name
description: 一句话说明做什么 + 什么时候触发。必须包含用户可能说的关键词。
---

# Skill 标题

## 何时使用
## 输入
## 步骤
## 输出
## 注意
```

硬性要求：

1. `name` 必须与目录名一致，只允许小写字母、数字、连字符。
2. `description` 必须写清单一的触发场景和关键词，建议 30–200 字。
3. `SKILL.md` 用 UTF-8，正文用中文或英文均可，但指令要可执行。
4. 需要跑脚本的 skill，脚本放在 `scripts/`，并在 `SKILL.md` 里写清调用命令。
5. 不要依赖某个会话的临时状态；所有路径、参数、输出位置都写进 skill。
6. 不提交密钥、token、账号、大模型权重、大二进制文件。

---

## Git 约定

```powershell
git add skills/<skill-name>
git commit -m "feat(skill): add gold-weekly-review"
git commit -m "fix(skill): correct COT percentile window"
git commit -m "docs(skill): clarify output format"
```

- 一个 commit 只做一件事；新增 skill 用 `feat(skill):`，修改用 `fix(skill):` 或 `refactor(skill):`。
- 提交前先跑 `validate.ps1`。
- 建议每隔一段时间打 tag，例如 `v2026.12`，方便回滚。

---

## 同步到 cc-switch

详细步骤见 [`docs/cc-switch-sync.md`](docs/cc-switch-sync.md)。三种方式：

| 方式 | 适合场景 | 更新方式 |
|---|---|---|
| **GitHub 仓库**（推荐） | 长期使用、多台机器、要自动检测更新 | push 后在 cc-switch 点「检查更新 / 更新」 |
| **ZIP 本地安装** | 不想推 GitHub、临时试用 | 重新打包；同名需先卸载再装 |
| **导入本机已有** | 已在 OpenCode/Claude 目录里跑通 | cc-switch 复制进 SSOT，之后以 cc-switch 为准 |

> 注意：cc-switch 的默认同步方式是 **copy**，不是实时软链。仓库改动后，需要按上表触发一次更新，才能分发到 Claude / Codex / OpenCode 等应用。
>
> 如果只想让 **OpenCode 立即读到**，用 `scripts/link.ps1 -Target opencode` 建目录 junction；这是开发调试用的快捷方式，不替代 cc-switch 的正式同步。

---

## 和现有全局 skill 的关系

`~/.config/opencode/skills` 和 `~/.claude/skills` 里已有一些第三方/历史 skill（alphaear-*、docx、pdf 等），**不自动搬进本仓库**。

- 只把「自己写的、要长期维护的」skill 放进 `skills/`。
- 如果要把某个现有 skill 纳管：把它完整复制到 `skills/<name>/`，跑 `validate.ps1`，确认无外部路径依赖，再提交。
- 不要在全局目录里直接改自定义 skill；否则下次同步会被覆盖或产生分叉。

---

## 一句话规则

**写/改 skill → 只改 `D:\project\chl-skills\skills\<name>\` → 校验 → 提交 → 用 cc-switch 同步。**
