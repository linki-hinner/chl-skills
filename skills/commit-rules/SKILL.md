---
name: commit-rules
description: 本项目（miaoyi 的 translator_backend / translator_web / translator_pdf）的提交与推送规则：磐畿仓库按对外版格式写「git commit -m "Add #XXJSznfy-N ..."  描述」且不写正文、按功能拆分、排除本地配置与无关改动、提交前构建门禁、SQL 只追加 ALTER、重写历史用 filter-branch 并 --force-with-lease、主线分支以 panji/develop 为准。用户要求提交、拆分提交、改提交信息、推送时使用。
---

# commit-rules

本 skill 是本机 miaoyi 项目提交/推送规则的唯一出处。目标：提交历史能被人读懂、能按功能回滚，且不把本地环境、别人未完成的工作或密钥带进仓库。

## 何时使用

- 用户要求「提交」「commit 一下」「按功能分多次提交」。
- 用户要求改提交信息、合并某个改动到已有提交、重写历史。
- 用户要求 push，或 push 被服务端 hook 拒绝需要处理。
- 提交前需要判断哪些改动该进、哪些不该进。

## 一、拆分：一个提交只做一件事

- **按功能拆，不按文件类型拆。** 同一功能的 controller / service / mapper / 前端页面 / 文案放在同一个提交；不同链路分开。
  例：`PDF 译后编辑支持句段编辑、确认与提交` 与 `PDF 译后编辑后重新生成目标文件` 是两条链路，必须两个提交。
- **不要一个提交同时包含功能 + 顺手重构 + 配置调整。** 需要时单独提一次改动（消息仍按第二节格式）。
- **无关的既有改动不代提交。** 工作区里属于别人/别的需求的修改（如别人的营销文案、邮件抄送名单）留在工作区，除非用户明确要求。
- **只提交用户指定的仓库。** 说「提交 PDF 的」就只动 PDF 仓库，不要顺手提交后端或前端。
- **提交前清理本次引入的死代码**：新加但无调用的接口/方法/字段/i18n key，先用 grep 确认 0 引用再决定删除或保留；删除后重新构建。

## 二、消息格式：磐畿仓库按「工作项 + 改动描述」写整行

磐畿 GitLab（`code-xxjs.rdcloud.4c.hq.cmcc:8022`）各仓库已开启「提交关联工作项」，推送时 hook 会检查每个新提交是否带 `#XXJSznfy-<N>`。缺号会被 `hook declined`，所以消息不是自由发挥，按下面固定写法。

### 2.1 磐畿仓库（必须带工作项号）

**以对外版仓库的现有历史为唯一参考**（`translator_backend_external`、`translator-web-external` 等）：

```
git commit -m "Add #XXJSznfy-6 文档翻译优化"  修复上传后最近文件列表不显示新记录
```

- **整行就是提交信息**，包括开头的 `git commit -m "..."` 字样——这是团队既成格式，不要「纠正」成干净标题。
- 引号后**两个空格**，再接本次改动的一句话描述；描述要能看出做了什么，不要写「优化」「修改」。
- **不写正文**（`%b` 为空）。多行说明、影响范围、兼容说明一律不要。
- 工作项号与标题只来自用户或真实需求（如 `#XXJSznfy-6 文档翻译优化`、`#XXJSznfy-17 用户管理`、`#XXJSznfy-30 委外-人声分离与背景音处理能力`），**不要编造编号**。
- 一批改动属于同一需求时复用同一个号；跨需求拆成多个提交，每个提交各自带号。
- 远端已有的旧提交不要为了「格式统一」去重写，除非用户明确要求。

### 2.2 没有 hook 的仓库（panzhou/origin 侧、PDF 仓库等）

仍用可读的纯中文标题，不加 `feat:` / `fix:` / `chore:` 前缀：

```
PDF 译后编辑支持句段编辑、确认与提交

- 编辑器句段查询支持 PDF，并返回句段所在页码
```

判断依据：看该仓库最近 10 条提交是否普遍以 `git commit -m "Add #XXJSznfy-` 开头。拿不准就先问用户，不要自己把两套写法混用。

### 2.3 交付合并类提交：单行，只写改了什么（2026-12-02 用户确认）

杨鑫交付这类「批量采纳外部改动」的合并不套 2.1 的工作项格式，用单行中文，**一次交付一个提交**：

```
合并杨鑫对外版H5 交付：首页图片翻译改为直接进拍照页，文案改为拍照翻译
合并杨鑫对外版PC 交付：邮箱脱敏，隐私政策更新
```

- 全角冒号 `：`、全角逗号 `，`，标点后不留空格；**单行写完，`%b` 为空**。
- 同一交付涉及多个仓库时，每个仓库各一条；同一仓库内的多个改动合并进这一条，不再按文件或功能拆。
- **一律不写**：`备注：…`、回退对照（「等同回退 2026-08-20 dec6754 相册交互…」）、hash / i18n key 的新旧清单、「是否保留待测试确认」、适配点解释、影响范围。这些只放汇报正文。
- 冒号后面只回答「改了什么」，最多两三个短语用逗号并列；不要写「优化」「修改」这类看不出内容的话。
- 措辞先给用户确认；用户已认可同类格式后可直接按此提交，改措辞仍需再确认。

## 三、不能提交的东西

| 类别 | 例子 |
| --- | --- |
| 本地环境配置 | `.env.development`、`vite.config.js` 的代理 target、`application-dev.yml` 里的本地库密码 / 邮箱口令 / `127.0.0.1` 服务地址 |
| 明文密钥 | 数据库密码、邮箱密码、jasypt 明文、token |
| 构建产物与日志 | `target/`、`*.log`、`dist`、临时截图 |
| 本地验收材料 | `.scratch/`、临时脚本、抓包结果 |
| 测试类 | `src/test/**`、`*Test.java`、`*Tests.java`；单测、复现/验收脚本默认不进提交，除非用户明确要求 |
| 别人的未完成改动 | 工作区里与本需求无关的修改 |
| 生成文件噪音 | 只有行尾差异的 `components.d.ts`（内容无 diff 时不要提交） |

判断方法：提交前逐个看 `git diff <file>`，出现密码、内网地址、个人目录时默认排除；用户明确要求提交时再单独说明风险。

## 四、暂存方式

- **只用显式路径 `git add <file...>`，禁止 `git add -A` / `git add .`。**
  本机工作区常混有上一轮遗留的已暂存文件，`-A` 会把它们卷进提交（曾把 `PdfEditStatDto` 卷进 `.gitignore` 的 chore 提交）。
- 提交前用 `git status --short` 核对暂存清单，主题不符的立刻 `git restore --staged <file>`。
- **同一文件承载多个功能的改动时按 hunk 暂存**（典型：三份 i18n）。
  做法：`git diff -- <file>` 取补丁，只保留目标 key 的 hunk，用 `git apply --cached -` 进暂存区，再提交；另一个 key 留给下一次提交。
- 新文件（`??`）要先 `git add` 才会进提交，别漏。
- **测试类不要进提交。** `src/test/**`、`*Test.java` 等默认留在工作区；用户明确要求时才提交，且要在回复里说明。

## 五、提交前门禁

1. 构建通过：
   - 后端 / PDF：`mvn -o -q -DskipTests package`（`JAVA_HOME` 指向 jdk-17，Maven 用 `F:\utils\apache-maven-3.9.6`）
   - 前端：`npx vite build`（没有 `npm run build`）
2. `git diff` 自检：无密钥、无本地路径、无调试代码。
3. SQL 规则（硬性）：
   - **不允许修改原有 `CREATE TABLE` 语句。**
   - 只允许在文件末尾追加 `ALTER TABLE ... ADD COLUMN ...`（可加 `AFTER` 保持字段顺序），注释写清日期与用途。
   - 新环境用完整脚本初始化；已有库已经加过列时不要重复执行（会报 Duplicate column）。

## 六、重写历史

### 6.1 重新拆分提交（未推送时用）

1. 先记录旧 HEAD：`git rev-parse HEAD`，用于事后比对。
2. `git reset --mixed <旧 HEAD 的父提交>`（保留工作区，清空暂存）。
3. 按功能分组重新 `git add` + `git commit`，消息按第二节。
4. 校验：`git diff <旧 HEAD> HEAD --stat` 应只剩用户明确要求的变化；再逐个 `git show --stat` 确认文件归属没串。
5. 报告新 hash 列表，并说明旧提交仍在 reflog，可回退。

### 6.2 批量改提交信息（filter-branch）

用于「给 N 个提交统一加工作项前缀」「清掉正文」这类纯信息改写：

1. **先 stash 本地脏文件**（典型是 `application-dev.yml`）：`git stash push -- <file>`。
   filter-branch 遇到未暂存改动会直接失败：`Cannot rewrite branches: You have unstaged changes`。
2. 确定基线 `<base>`：是**最新远端主线提交**（后端当前是 `panji/develop`），范围 `<base>..<branch>`。
3. msg-filter 写成 UTF-8 脚本放临时目录，再引用，**不要把含中文的 filter 直接拼在命令行**（PowerShell 5.1 转义会坏）：
   - 加整行前缀：`printf '%s' 'git commit -m "Add #XXJSznfy-6 文档翻译优化"  '; cat`
   - 只留首行（去正文）：`head -n 1`
   ```powershell
   git filter-branch -f --msg-filter "sh '<脚本路径>'" -- <base>..develop
   ```
4. 校验三件事：
   - `git log --format='%h | %s | body=[%b]' -N`：格式对、正文为空
   - 改写前后 `git rev-parse 'HEAD^{tree}'` 相同 → 代码没变，**不用重新构建**
   - `git diff <旧 tip> HEAD` 为空
5. `git stash pop` 恢复本地配置，并确认脏文件回到工作区。
6. 已推送过的提交重写后普通 push 一定失败，用：
   `git push <remote> <branch>:<branch> --force-with-lease=refs/heads/<branch>:<旧 hash>`
   必须先取得用户同意，并在回复里给出新旧 hash 对照。

## 七、推送

1. **先 `git fetch <remote>`**，确认远端是否有新提交，避免覆盖。
2. **确认目标是真正的主线分支。** 类似 `dev` / `develop` 并存时先看远端最近提交谁更新，别凭记忆推：
   - `translator_backend` → `panji/develop`（2026-11-18 确认；`panji/dev` 已过时并于当日删除）
   - `translator_backend_external` / `translator_mob` → `panji/develop`
   - `translator_web` / `translator-web-external` → `panji/dev`
3. 只推用户指定的仓库和分支；远端名先确认（后端、前端 `panji`，PDF 仓库 `company` / `rdcloud` 等）。
4. **禁止 `--force`。** 重写已推送提交时用 `--force-with-lease=refs/heads/<branch>:<旧 hash>`，并先征得用户同意。
5. `hook declined` 先读 hook 原文再处理：
   - 「提交关联工作项」→ 缺 `#XXJSznfy-<N>`：按 6.2 补号重写提交再推，不要反复原样重试。
   - protected / 无权限 → 不重试、不强推；把同一提交推到说明用途的新分支，报告 `remote/branch -> hash`，提示走 MR 或找管理员。
   - 实测：`--force-with-lease` 推 `develop` 能成功；force 推临时特性分支反而被同一 hook 拒绝。被拒时按文本判断，不要凭猜测下结论。
6. 推送后用 `git ls-remote --heads <remote>` 或 `git log <remote>/<branch>` 核对远端 hash，并在回复里给出实际结果。

## 八、提交后检查

- `git status --short`：应只剩有意保留的未提交项（本地配置、无关改动）。
- `git log --oneline -5`：消息是否符合对应仓库格式（磐畿仓库：整行含 `#XXJSznfy-`，无正文），顺序是否符合功能依赖。
- 回复用户时列出：提交 hash、消息、文件数、构建结果、未提交项及原因。

## 九、常见事故清单（都发生过）

| 事故 | 规避 |
| --- | --- |
| `git add .` 把之前遗留的已暂存新文件带进无关提交 | 显式路径 + 提交前核对 staged 清单 |
| 提交信息带 `feat:` 前缀，与仓库风格不一致 | 首行直接写中文内容 |
| 把 `application-dev.yml` 的本地密码/本地地址提交 | dev 配置默认排除，只提交 prod/sit 的正式地址 |
| 改 SQL 时直接改 `CREATE TABLE` | 只追加 ALTER |
| 消息里写「更新」看不出改了什么 | 写清范围 + 动作 + 影响 |
| 强推覆盖他人提交 | 先 fetch，禁止 force，冲突时问用户 |
| 把提交推到已过时的 `dev`，而主线其实是 `develop` | push 前对比远端 `dev` / `develop` 最近提交，确认主线再推（后端 2026-11-18 起以 `panji/develop` 为准） |
| 磐畿仓库提交只写 `Add #XXJSznfy-6` 或只写描述 | 按对外版格式：`git commit -m "Add #XXJSznfy-6 文档翻译优化"  描述`，引号后两空格，不写正文 |
| 为了格式统一去重写远端已有旧提交 | 只重写本次要推的区间，旧提交保持原样 |
| 给已推送提交改信息后直接 push | 一定失败；用 `--force-with-lease` 带旧 hash，并先征得用户同意 |
| filter-branch 前没处理本地脏文件 | 先 `git stash push -- <file>`，改完 `stash pop`；否则报 `Cannot rewrite branches` |
| 只看 hook 首句就断定「没权限」 | 读完整 hook 文本：缺工作项号要补号重写，protected 才改推新分支 |
