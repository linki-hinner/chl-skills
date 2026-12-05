# custom-skills — Agent 工作规则

本仓库是 `D:\project` 下**自定义 skill 的唯一事实来源**。

## 触发条件

当用户说以下任何一类话时，进入本仓库工作：

- 「写一个 skill」「新建 skill」「做一个技能」
- 「改一下 skill」「优化 skill」「这个 skill 有问题」
- 「skill 模板」「skill 结构」「skill 怎么打包」
- 提到某个自定义 skill 的名字

## 必须遵守

1. **只改本仓库**：所有新增/修改都落在 `skills/<name>/`。
2. **不要直接改全局目录**：
   - `~/.claude/skills/`
   - `~/.config/opencode/skills/`
   - `~/.cc-switch/skills/`
   这些是分发目标，改了会在下次同步时被覆盖。
3. **先读后写**：改已有 skill 前，先完整读它的 `SKILL.md` 和相关脚本，保持原有风格。
4. **name 与目录名一致**：小写字母、数字、连字符，例如 `gold-weekly-review`。
5. **description 写清触发词**：用户可能怎么问，就写进 description。
6. **可执行**：步骤、命令、输入、输出路径都要具体；不要写「根据情况分析」这种空话。
7. **提交前校验**：运行 `scripts/validate.ps1`，通过后再 commit。
8. **提交信息**：`feat(skill): ...` / `fix(skill): ...` / `docs(skill): ...`。
9. **不提交**：密钥、token、账号、模型权重、大文件、`dist/` 下的 ZIP。

## 标准工作流

```powershell
cd D:\project\custom-skills

# 新建
powershell -ExecutionPolicy Bypass -File .\scripts\new-skill.ps1 -Name <name> -Description "<description>"

# 修改：直接编辑 skills\<name>\SKILL.md 及 scripts/ references/

# 校验
powershell -ExecutionPolicy Bypass -File .\scripts\validate.ps1

# 提交
git add skills\<name>
git commit -m "feat(skill): add <name>"

# 需要 ZIP 给 cc-switch 本地安装时
powershell -ExecutionPolicy Bypass -File .\scripts\package.ps1 -Name <name>
```

完成后告诉用户：

- 改了哪个 skill、改了什么；
- 校验是否通过；
- 去 cc-switch 用哪种方式同步（GitHub 更新 / ZIP 安装 / 导入本机已有）。

## SKILL.md 最小结构

```markdown
---
name: skill-name
description: 做什么 + 何时触发 + 关键词。
---

# Skill 标题

## 何时使用
## 输入
## 步骤
## 输出
## 注意
```

## 脚本约定

- PowerShell 脚本放在 `scripts/`，用 `param()` 声明参数，失败时 `exit 1`。
- Python 脚本放在 skill 自己的 `scripts/` 下，避免依赖全局工作目录。
- 脚本里不要写死用户目录；用 `$env:USERPROFILE` 或相对路径。
- 有外部依赖时，在 `SKILL.md` 里写清安装命令。

## 与 cc-switch 的分工

- **本仓库**：内容生产（source of truth）。
- **cc-switch**：安装、启用/停用、分发到 Claude / Codex / OpenCode、更新检测。
- 不要在本仓库里模拟 cc-switch 的同步；需要本地调试时用 `scripts/link.ps1`。
