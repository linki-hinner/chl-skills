---
name: agent-team
description: 原型优先的两阶段工作流：先用最小纵向切片验证业务口径与主流程，用户确认后再进入三角色交付流水线（grill-with-docs/to-spec/to-tickets、编码/测试 agent、门禁、双轴审查、验收）。用于新 feature、需求不确定、原型验证、多 agent 协作、对抗测试、验收包，或相关流程问题。
---

# agent-team

工作流分两阶段：**原型模式**（默认，最小成本验证）和**交付模式**（设计冻结后，完整门禁）。

- **原型模式**：主 agent 或 1 个编码 agent 做一条纵向切片，保留 2–3 条基础 TDD 测试，**默认不落任何文档**；不写 ADR/spec/tickets、不派测试 agent、不做双轴审查和验收包。结论在对话里确认；只有用户明确要求留档时才写一页 `prototype.md`。
- **交付模式**：**主 agent** 产出文档链（ADR/术语表 → spec → tickets），驱动**编码 agent** 与**测试 agent** 循环迭代，直到测试通过、无阻塞 Bug，最后产出**渐进式用户验收包**。主 agent 是唯一与用户对话、唯一做决策的角色；编码与测试 agent 只看文档和代码。

本 skill 自包含文档链三件套（`references/grill-with-docs.md`、`to-spec.md`、`to-tickets.md`），不再依赖外部同名 skill；项目事实放 `references/project-profile.md` 或项目根 `docs/agents/team.md`。

## 两种模式（默认先原型）

| 模式 | 何时用 | 目标 | 产物 | 明确不做 |
|---|---|---|---|---|
| **原型** | 新 feature、业务/代码/技术假设未定、跨仓库、需求含“先跑通/最小成本” | 验证业务口径与主链路 | 可运行切片 + 2–3 条基础测试（默认不落文档） | 原型文档/evidence、ADR/spec/tickets、测试 agent、双轴审查、验收包、完整 verify、配置化/通用抽象 |
| **交付** | 原型 `confirmed`，或需求明确且改动小 | 可交付、可验收、可回滚 | ADR/术语表 + spec + tickets + 完整测试 + 审查 + 验收包 | 在需求未确认时提前包装成“完成” |

原型细节与预算见 `references/prototype.md`。**默认先原型**；只有需求明确、路径熟悉、改动小（修已知 Bug、加一个字段）才可直接进入交付模式。

下文用 `$TEAMCTL` 代指 agent-team 目录下的 `scripts/teamctl.py`：本机源文件是 `F:\agent-workbench\myskill\agent-team\scripts\teamctl.py`，安装后指向对应的安装目录。

## 开工第一步

1. 加载 `workbench-nav`，读 `F:\agent-workbench\Workbench\workbench.md`（位置、红线、本机环境）。
2. 读项目侧 `AGENTS.md` / `CONTEXT.md` 与 `references/project-profile.md`；项目根有 `docs/agents/team.md` 时以项目文件为准。
3. **先判模式**：新 feature / 口径未定 / 技术假设未验证 → 读 `references/prototype.md` 走原型；需求明确且改动小 → 直接进交付。
4. 首次使用或换机器：`python "$TEAMCTL" doctor`，必要时 `smoke --backend <name>` 冒烟。

## 角色与技能链

| 角色 | 实现 | 使用 skill | 职责 | 不负责 |
|---|---|---|---|---|
| 原型执行者 | 主 agent 或 1 个编码 agent | 本 skill + `references/prototype.md` | 做最小纵向切片、2–3 条基础 TDD 测试、演示并在对话中确认结论；默认不落文档 | 不写 ADR/spec/tickets、不派测试 agent、不做双轴审查/验收包 |
| 主 agent | 当前宿主 | 本 skill + 内置文档链 + `verify-gate` | 打磨方案、spec/tickets、派发、裁决、验收 | 不亲自编码、不写测试逻辑（原型阶段例外，可直接写最小切片） |
| 编码 agent | codex / opencode | 1 条测试先行约束 + 编译门禁 | 先写 1 条失败测试，再实现主代码，保证编译通过 | 不改 spec/tickets；不做全量测试；不删已有测试 |
| 测试 agent | codex / opencode | `adversarial-testing` + `references/testing-agent.md` + `verify-gate` | 补齐/适配测试、`verify`、对抗测试、出报告 | 不改业务代码 |

## 文档链（内置，仅交付模式）

> 原型阶段不产出 ADR/术语表/spec/tickets；原型 `confirmed` 后再启动本链。

```
references/grill-with-docs.md ──→ ADR + 术语表（docs/，子 agent 必须遵守）
references/to-spec.md         ──→ spec（含 Testing Decisions：seam 契约 + 红测试）
references/to-tickets.md      ──→ tracer-bullet tickets（声明阻塞边，.scratch/<feature>/issues/）
```

设计问题先读 `references/design-vocabulary.md`：seam、模块深度、deletion test、design-it-twice。

## 工作流

```
【原型模式】
用户 ⇄ 原型执行者（1 条纵向切片 → 2–3 条基础测试 → 演示 → 对话确认）
  ├─ rejected / exploring → 改方向或再做一轮（不扩范围）
  └─ confirmed → 进入交付模式

【交付模式】
用户 ⇄ 主agent（grill-with-docs → to-spec → to-tickets）
主agent → 编码agent（1 条红测试 → 实现 → 编译） → 测试agent（补测/verify + 对抗 → 报告）
报告 → 主agent（双轴审查 + 裁决）
  ├─ 阻塞 Bug → 修复清单回同一编码 agent → 同一测试 agent 复测 → …
  └─ 通过/无阻塞 → ticket 置 test-passed，取下一个 frontier 或进入验收
```

- **循环单位 = 一个 ticket**。`test-passed` = 编码 + 测试 + 主 agent 裁决；`done` 还须用户验收。
- **状态机（唯一词表）**：`ready-for-agent` → `in-progress` → `test-passed` → `done`；架构变化只追加 `superseded-by-<NN>`。
- **同一 ticket 固定配对**：修复只回原编码 agent，复测只由原测试 agent 执行；换人须主 agent 裁决并交接上下文。
- **frontier 由命令算，不靠猜**：`python "$TEAMCTL" frontier --feature-dir .scratch/<feature> --pick`。

## 门禁分层

| 阶段 | 负责 | 硬门槛 | 不要求 |
|---|---|---|---|
| 原型 | 主 agent / 1 个编码 agent | 1 条纵向切片可运行 + 2–3 条基础 TDD 测试 + 用户对话确认方向（默认不落文档） | 全量测试、`mvn verify`、双轴审查、验收包、ADR/spec/tickets、原型文档/evidence、配置化/通用抽象 |
| 编码 | 编码 agent | 1 条行为/回归测试先红后绿（贴命令与失败输出）+ `mvn -o compile` 退出 0 | 全量测试、`mvn verify`、穷举边界 |
| 测试 | 测试 agent | `test-compile` 通过、核心测试补齐、`mvn -o verify` 通过、对抗测试报告 | 改业务代码 |
| 交付 | 主 agent | 亲自重跑 `verify` + 双轴审查 + 裁决报告 | 重复测试 agent 的全量工作 |

- **原型阶段只做 2–3 条基础测试**：主路径 1 条、关键失败 1 条即可；不碰真实中间件、不做边界矩阵、不追求覆盖率。原型测试是“验证假设”，不是“交付凭据”。
- **测试先行只做一条**：交付阶段编码 agent 在 spec 约定的 seam 上写**一个**能稳定复现问题/验收标准的失败测试，记录红色输出，再实现到绿色。其余边界交测试 agent；不要求红绿全矩阵（避免拖慢交付）。
- 编码 agent 可以自测，但不作为交付条件；`test-compile` / `verify` 失败交测试 agent。
- **不得删除已有测试**；接口变更优先加 `default` 方法或交测试 agent 适配。
- 同一条门禁命令就地重试上限 2 次；ticket 级修复默认 3 轮，超限停下向用户汇报。

## 路由表

| 你是谁 / 到了哪一步 | 读什么 |
|---|---|
| 主 agent / 原型执行者，新 feature 或需求不确定 | `references/prototype.md`（模式选择、预算、切片、默认不落文档、升级条件） |
| 主 agent，原型 confirmed 后开始交付 | `references/orchestrator.md`（盘点、spec、拆票、派发、裁决、issue 纪律） |
| 主 agent，打磨/写文档 | `references/grill-with-docs.md`、`to-spec.md`、`to-tickets.md` |
| 编码 agent（被派发） | 只用派发词：红测试 + 实现 + 编译；不加载本 skill |
| 测试 agent（被派发） | `adversarial-testing` + `references/testing-agent.md` |
| 主 agent，审查/裁决 | `verify-gate` 及其 `references/code-review.md`（双轴审查） |
| 主 agent，交付/验收 | `references/acceptance.md` + `user-acceptance` |
| 主 agent，交付后复盘 | `references/retro.md` |
| 任何 agent，找文件/起服务/跑构建 | `workbench-nav` |

## 目录约定（唯一出处）

```
$PROJ/
├── docs/                                   # ADR、术语表、项目规则
├── .scratch/<feature>/
│   ├── prototype.md                        # 可选：用户明确要求留档时才写
│   ├── spec.md                             # 交付模式：原型 confirmed 后再写
│   ├── issues/                             # 01-xxx.md…（编号即依赖序）
│   ├── prompts/                            # round-<N>-<role>-prompt.md / .DONE / .BLOCKED
│   ├── rounds/                             # round-<N>-coding.md、progress、worktree/merge json
│   ├── test-runs/<YYYY-MM-DD>-<名称>/       # report.md + scripts/ + evidence/
│   ├── acceptance/                         # READY.md / MANUAL.md / scripts/
│   └── ACCEPTANCE-<日期>.md                # 只做索引与结论
```

临时文件不许散在 feature 根目录或 `.scratch` 根目录；要么归位，要么下一轮清理。

## 并发与 worktree（同仓库多 ticket，仅交付模式）

> 原型阶段不建 worktree、不并行派发；原型只做一条切片。

只有**互不依赖、改动文件不重叠**的 frontier ticket 才能并行。每个 ticket 一个 worktree，主 agent 自己负责合并：

```bash
# 1. 取一个 ready ticket
python "$TEAMCTL" frontier --feature-dir .scratch/<feature> --pick

# 2. 建 worktree（默认分支 teamctl/<name>，路径在 .git/teamctl-worktrees/）
python "$TEAMCTL" worktree create --repo <repo> --feature-dir .scratch/<feature> --name t07 --base <integration-branch>

# 3. 派发编码 agent，workdir 用 worktree 路径
python "$TEAMCTL" dispatch --backend codex --feature-dir .scratch/<feature> --name t07 \
  --workdir <worktree-path> --prompt .scratch/<feature>/prompts/round-1-coding-prompt.md

# 4. 回收后合并（可带交付级检查；失败可回滚）
python "$TEAMCTL" merge --repo <repo> --feature-dir .scratch/<feature> --name t07 \
  --into <integration-branch> --check "mvn -o -q compile" --abort-on-fail

# 5. 清理
python "$TEAMCTL" worktree remove --repo <repo> --feature-dir .scratch/<feature> --name t07 --delete-branch
```

串行 ticket（共享文件/接口）不建 worktree，直接在集成分支上派发。合并冲突一律回主 agent 裁决，子 agent 不自行解冲突。

worktree 模式下 `--feature-dir` 仍指向主仓库的 `.scratch/<feature>`；codex 后端的 `backends.json` 已带 `--add-dir {feature_dir}`，worker 能写工作树之外的进度/DONE/报告。opencode 后端靠 `--auto` 放行。

并行时重复 2–4 步即可，**每个 ticket 的 name/worktree 必须唯一**；`merge` 由主 agent 串行排队，避免同时写集成分支。同一接口或同一批文件的 ticket 不要并行。

## teamctl 命令

| 命令 | 用途 |
|---|---|
| `doctor` / `smoke` | 首次或环境变更时验证 Python、配置、后端通道 |
| `dispatch` / `status` / `wait` / `collect` / `kill` / `list` | 后台派发与回收，文件契约见「长任务可靠性」 |
| `frontier` | 解析 `issues/*.md` 的 Status/Blocked by，输出可开工 ticket |
| `prototype` | 可选：用户明确要求留档时生成 `prototype.md` 并打印原型预算清单 |
| `worktree create/list/remove` | 每 ticket 独立工作树与分支 |
| `merge` | 把 worker 分支合入集成分支，可选 `--check` 与失败回滚 |

## 派发执行纪律（硬约束，交付模式）

> 原型阶段默认不派发；确需派发只派 1 个编码 agent，不走测试 agent/多轮循环。

1. **派发词先落文件**：`prompts/round-<N>-<coding|testing>-prompt.md`，用团队约定路径传参，便于追溯与续跑。
2. **长任务后台 + 主动轮询**：`teamctl dispatch` 后定期 `status`/`wait`；不要用前台长时间阻塞。
3. **Windows/PowerShell**：中文 prompt 先设 UTF-8；不要把超长多行参数塞进命令行，走 prompt 文件；不要在子 PowerShell 里再包一层 codex。
4. **派发前置自检**：prompt 文件存在、日志目录存在、中间件已由主 agent 拉起、进程真起来了（`tasklist` + 日志有内容）。
5. **绝对路径**：产物、prompt、feature 目录一律写绝对路径，避免子 agent 落到仓库根目录。
6. **编码派发词只列核心行为**，不列“必须覆盖 N 条测试”；边界交测试 agent。
7. **失败先查指南**：同一调用方式连续失败两次即停下对照本 skill，不自行发明调用姿势。

## 长任务可靠性（中断与完成判定）

只认文件系统，不认通知；进程活着 ≠ 在干活：

1. **产物契约**：进度文件 `rounds/<name>-progress.md`（mtime 即心跳），收尾最后动作写 `prompts/<name>.DONE`；阻塞写 `.BLOCKED`；没有 DONE 就是没完成。
2. **完成判定**：DONE → 产物真实存在（读回核对）→ 按阶段核查凭据（编译 / verify）。三者缺一按中断处理。
3. **死亡判定**：进度 mtime 超 15 分钟未变且进程消失才判中断；一次无响应不下结论。
4. **中断 = 续跑**：派发词指向同一进度文件，“从中断处继续，已完成步骤不重做”。
5. **一次派发 ≤ 一张 ticket 的一个阶段**；编码阶段默认 20–30 分钟上限，超时收编译结果。
6. **回收查删除**：`git status --short` / `git diff --name-status` 检查已有测试是否被删；发现即从 git 恢复。

## 结果回收纪律

只看轻量状态：进度 mtime、DONE、报告文件是否存在；原始日志只在复现或裁决时引用。

1. DONE 出现前不进入回收；出现后先读结论、阻塞项、证据路径、退出码。
2. 第一层读 DONE + 报告结论；第二层读 BLOCKED BUG 与阻塞项；第三层才开证据日志。
3. 原始日志归档到 `prompts/*-exec.log` 或 `test-runs/*/evidence/`，报告只链接。
4. 无 DONE 先按中断续跑，不把半截过程当报告结论。

## 交付后复盘

feature 关闭后按 `references/retro.md` 做一次 15 分钟复盘：把“这次踩的坑”转成导航指针、自动检查或 coding standard；只改环境，不改业务代码。

## 规则

- **本 skill 是多 agent 工作流的唯一主线**；`multi-agent-workflow` 只是兼容别名。
- **新 feature 默认先原型**：原型 `confirmed` 前不写 ADR/spec/tickets、不派测试 agent、不做双轴审查/验收包；用户确认后才进入交付模式。
- **原型默认不落文档**：只保留代码 + 2–3 条基础 TDD 测试，结论在对话里确认；`prototype.md`、evidence 和验收类文档仅在用户明确要求留档时写。
- **原型代码不是交付代码**：升级交付时必须补测试、真实中间件验证、审查与配置化，不能因为“原型跑通”跳过门禁。
- **原型超预算就停**：先汇报验证到什么、还缺什么，不继续堆功能；详见 `references/prototype.md`。
- 交付模式的需求与变更只经 spec/tickets 流转；改需求 = 主 agent 经用户确认后改 spec。
- seams 一经 spec 约定，编码与测试 agent 都不得绕开或私自新增。
- 每份测试报告的阻塞 Bug 须主 agent 逐条裁决（修/不修/降级需求）后才生效；非阻塞只归档。
- 子 agent 自述一律核查凭据后采信；不得虚构产出。
- **用户确认前不宣称「完成」、不改 `done`**；确认后写关闭记录并提交，commit 带 `[verified]`。
- 集成测试与中间件规则、项目仓库名、构建命令一律以 `references/project-profile.md` 和项目 `docs/agents/team.md` 为准。
