# myskill

本机 agent skill 的**源仓库**（唯一权威源）。改 skill 只改这里；同步到各 agent 的安装目录由用户本人执行，agent 不写安装目录。

```
myskill/
├── <自有 skill>/            ← 直接编辑，SKILL.md + references/
│   ├── adversarial-testing/      对抗性测试
│   ├── agent-team/               多 agent 交付流水线（主线，内置文档链 + teamctl）
│   ├── background-task-watch/    小时级后台任务定时看守
│   ├── commit-rules/             miaoyi 仓库提交/推送规则
│   ├── multi-agent-workflow/     agent-team 的兼容别名
│   ├── mumu-emulator/            MuMu 模拟器 CLI 自动化
│   ├── user-acceptance/          用户验收包
│   ├── verify-gate/              交付前机械验证门禁
│   ├── web-mic-audio-injection/  假麦克风音频注入
│   ├── wechat-export/            微信聊天记录导出/解密/分析（SIWX）
│   └── workbench-nav/            开工前必读工作台地图
└── <vendored 上游仓库>/     ← 带自己的 .git，已被 .gitignore 忽略，需单独 clone
    ├── web-access/
    ├── skills/
    ├── mineru-ai/
    └── Pretty-mermaid-skills/
```

## 首次 clone（新机器）

```bash
git clone <本仓库> myskill
cd myskill

# vendored 上游仓库：不随本仓库提交，必须单独拉
git clone https://github.com/eze-is/web-access            web-access
git clone https://github.com/anthropics/skills            skills
git clone https://github.com/MinerU-Extract/mineru-ai.git mineru-ai
git clone https://github.com/imxv/Pretty-mermaid-skills.git Pretty-mermaid-skills
```

说明：

- 四个 vendored 目录都是独立 git 仓库，本仓库只保留忽略规则，不保存它们的内容；不 clone 就只有空目录。
- `skills/` 是 Anthropic 官方 skill 合集，实际 skill 在其内部的 `skills/` 子目录（如 `skills/skills/docx`）。
- 只想跑起来可以加 `--depth 1`；需要看上游历史就去掉。

## 更新

| 对象 | 做法 |
|---|---|
| 本仓库自有 skill | `git pull`（是否更新由用户决定） |
| vendored 仓库 | 进入各自目录 `git pull`；不要用 `npx skills update`（整目录删除重装，会直接写 agent 安装目录） |
| 同步到 agent | 由用户本人复制，排除 `.git`；agent 只报告需要同步的文件 |

## 约定

1. 一个 skill 一个目录，入口固定为 `SKILL.md`（YAML frontmatter：`name`、`description`）；补充材料放 `references/`，可执行脚本放 `references/` 或 `scripts/`。
2. `description` 要写清“做什么 + 什么时候用”，它是唯一触发依据。
3. 只改本仓库源文件；不写入、不复制到 `~/.config/opencode/skills/`、`~/.codex/skills/`、`~/.claude/skills/` 等安装目录。
4. 提交按功能拆分，一个提交只做一件事；提交信息用中文、50 字以内，说明改了什么。
5. 被忽略的内容：`*.zip`、`.zhanlu/`、`__pycache__/`、`*.pyc`，以及上面四个 vendored 仓库。
