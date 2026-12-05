# 用 cc-switch 同步自定义 skill

本仓库是内容源，cc-switch 负责安装、启用/停用和分发到 Claude Code / Codex / OpenCode 等应用。

> 当前本机 cc-switch 设置：
> - Skill 主副本：`~/.cc-switch/skills/`（`skillStorageLocation = cc_switch`）
> - 同步方式：**复制**（`skillSyncMethod = copy`）
>
> 这意味：仓库改动后，需要在 cc-switch 里触发一次「更新 / 重装 / 导入」，才会分发到各应用。

---

## 方式 A：GitHub 仓库（推荐，支持自动更新检测）

适合长期维护、多台机器。cc-switch 通过 SHA-256 内容哈希检测远端变化。

### 第一次

1. 仓库已经存在：`git@github.com:linki-hinner/chl-skills.git`（本机 `origin` 已配置为等价的 HTTPS 地址）。首次推送只需：

   ```powershell
   cd D:\project\chl-skills
   git push -u origin main
   ```

   > **当前仓库是 private。** cc-switch 直接拉取私有仓库可能失败；如果 cc-switch 的「仓库」页读不到技能，把仓库改成 public，或改用方式 B（ZIP）。

2. 打开 cc-switch → **Skills** → **仓库管理** → **添加仓库**，填写：

   | 字段 | 值 |
   |---|---|
   | Owner | `linki-hinner` |
   | Name | `chl-skills` |
   | Branch | `main` |
   | Subdirectory | `skills` |

3. 回到 **Skills → 仓库**，找到本仓库的 skill，点 **安装**，在「安装到」里勾选 Claude Code / OpenCode / Codex。

### 以后每次修改

```powershell
cd D:\project\chl-skills
# 编辑 skills/<name>/...
powershell -ExecutionPolicy Bypass -File .\scripts\validate.ps1
git add skills/<name>
git commit -m "fix(skill): ..."
git push
```

然后 cc-switch → **Skills → 已安装 → 检查更新**，出现「可更新」后点 **更新**（或「全部更新」）。

> 注意：cc-switch 更新会用仓库内容替换本地目录；在 cc-switch 的 SSOT 目录里手改的内容只会留在备份里。

---

## 方式 B：ZIP 本地安装（不想推 GitHub）

适合临时试用、单机使用。

```powershell
cd D:\project\chl-skills
powershell -ExecutionPolicy Bypass -File .\scripts\package.ps1 -Name <skill-name>
# 产物：dist\<skill-name>.zip（内含 <skill-name>\SKILL.md）
```

然后 cc-switch → **Skills** → **添加 Skill** → **从 ZIP 安装**，选择 ZIP，并勾选目标应用。

更新时：

1. 重新 `package.ps1`；
2. 如果同名 skill 已安装，先在 cc-switch 里 **卸载**（卸载会自动备份）；
3. 再「从 ZIP 安装」。

> ZIP 方式没有自动更新检测；每次改完都要重新打包安装。

---

## 方式 C：导入本机已有（一次性迁移/调试）

当 skill 已经在 OpenCode 或 Claude 的目录里跑通，想收编进 cc-switch：

```powershell
cd D:\project\chl-skills
powershell -ExecutionPolicy Bypass -File .\scripts\link.ps1 -Target opencode
# 或 -Target claude
```

这会在 `~/.config/opencode/skills/<name>`（或 `~/.claude/skills/<name>`）创建指向仓库的目录 junction。

然后 cc-switch → **Skills** → **添加 Skill** → **导入本机已有**，选中这些 skill。cc-switch 会把它们**复制**进 `~/.cc-switch/skills/` 并由它管理。

> 导入是复制，不是持续同步。导入后请以 cc-switch 的 SSOT 为准；后续修改本仓库，走方式 A 或 B 更新。
>
> `link.ps1` 只用于本地开发时让 OpenCode 立即读到最新内容，不要把它当成正式分发手段。
>
> 开发结束用 `scripts\unlink.ps1 -Target opencode` 移除 junction；不要用 `Remove-Item` 直接删 junction（PowerShell 5.1 会误判）。

---

## 验证是否生效

1. cc-switch → **Skills → 已安装**，确认对应 skill 在目标应用列是开启状态。
2. 检查分发目录：

   ```powershell
   Get-ChildItem ~\.config\opencode\skills
   Get-ChildItem ~\.claude\skills
   ```

3. 重启对应的 AI 工具/会话，让 skill 列表重新加载。
4. 在对话里用 `description` 中的触发词测试，例如「黄金周度复盘」。

---

## 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| cc-switch 里看不到新 skill | 只改了仓库，没安装/导入 | 走方式 A 或 B |
| 改了仓库，工具里没变化 | 同步方式是 copy，且没点更新 | cc-switch 点「检查更新/更新」，或重新打包安装 |
| ZIP 安装被跳过 | 同名 skill 已存在 | 先卸载同名 skill，再安装 |
| GitHub 仓库读不到 | 私有仓库/网络问题 | 改 public，或改用 ZIP |
| 想直接手放 `~/.cc-switch/skills` | cc-switch 用数据库管理，裸目录不显示 | 用「导入本机已有」或 ZIP，不要手塞 |

---

## 建议

- 正式长期维护用 **方式 A（GitHub）**，更新最省事。
- 只在本机快速迭代时用 **方式 C（link + 导入）** 或 **方式 B（ZIP）**。
- 无论哪种方式，**内容只在本仓库改**，不要在 `~/.cc-switch/skills` 或应用目录里改。
