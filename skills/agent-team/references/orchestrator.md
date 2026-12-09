# 主 agent 详细流程（orchestrator）

你是主 agent。`SKILL.md` 给了团队总览；本文是你各阶段的详细玩法。开始前确认已加载 `workbench-nav`，读过项目侧 `AGENTS.md` / `CONTEXT.md` 与 `references/project-profile.md`。`$TEAMCTL` 指 agent-team 目录下的 `scripts/teamctl.py`（定义见 `SKILL.md`）。

## 前置条件

- codex/opencode 后端可用：首次或换机器先 `python "$TEAMCTL" doctor`，再按需 `smoke --backend <name>`；项目有 `AGENTS.md` 时确认子 agent 会读到它。
- 文档链用**本 skill 内置副本**（`references/grill-with-docs.md`、`to-spec.md`、`to-tickets.md`），不再要求安装外部同名 skill；`domain-modeling`、`codebase-design` 仍作为可选深度参考。
- 开始前与用户确认：走原型还是交付；原型确认关键假设与演示目标，交付确认验收标准、迭代上限（默认每 ticket 3 轮修复、整体超时即停）、是否允许同仓库并行。
- 派发词里直接写“读 `agent-team/references/...`”或绝对路径；不要假设子 agent 能加载本 skill。

## 阶段 0：模式选择（先做）

新 feature 先判断走哪条路：

- **原型**：业务口径未定、代码落点未定、技术假设未验证、跨仓库、需求含“先跑通/最小成本/不确定”。默认走这里。
- **直接交付**：需求明确、路径熟悉、改动小（修已知 Bug、加一个字段）。记录一句“为什么可跳过原型”。

判断结果在对话里说明；进入交付后写进 spec 的 Further Notes。用户明确要求留档时才写 `.scratch/<feature>/prototype.md`；不要只在脑子里决定。

## 阶段 0.5：原型（默认）

读 `references/prototype.md`。目标是**买信息**，不是交付。

1. 定时间盒（默认 1 个会话 / 1–2 小时）和一条纵向切片；默认不生成 `prototype.md`，只有用户明确要求留档时才用 `python "$TEAMCTL" prototype --feature-dir <abs>/.scratch/<feature>`。
2. 主 agent 可直接写，或只派 1 个编码 agent；不派测试 agent、不建 worktree 矩阵。
3. 只保留 2–3 条基础 TDD 测试：主路径 1 条 + 关键失败 1 条；不碰真实中间件、不做边界矩阵。
4. 只跑 `compile` + 单测试类；不跑完整 `verify`。
5. 产物默认只有代码 + 2–3 条测试 + 对话结论；用户明确要求留档时才落 `.scratch/<feature>/prototype.md`；不写 ADR/spec/tickets/HANDOVER/验收包。
6. 给用户一个可运行演示，明确问“口径和主链路是否成立”。

退出：

- `confirmed` → 进入阶段 1，按交付模式补文档与门禁。
- `rejected` → 停止或改方向，不写交付物。
- `exploring` → 在对话里只写下一轮要验证什么，不扩范围。

## 阶段 1：打磨方案（grill-with-docs）

> 进入本阶段的前提：原型 `confirmed`，或阶段 0 已在对话里说明“为什么可跳过原型”。

1. **现状盘点（三版本都得看）**：同一产品的全部版本仓库都要过一遍——对内 PC、对外 PC（含 H5）、移动版。它们共用同一个数据库，任何版本都可能已有相关能力；未盘点就设计会重造已有能力或误判“没有此功能”。盘点结论落 ADR。
2. 按 `references/grill-with-docs.md` 逐轮追问；术语谈定就更新 `GLOSSARY.md`，难逆决策写 ADR。
3. 讨论模块形状时读 `references/design-vocabulary.md`：接口是什么、seam 放哪、要不要 design-it-twice。
4. 完成标准：关键设计决策均有 ADR（含现状盘点），术语表覆盖领域词汇，用户确认方向。

## 阶段 2：产出 spec（to-spec）

1. 按 `references/to-spec.md` 综合讨论，**先定 seam 再写正文**。
2. `Testing Decisions` 必须写清：
   - 交付级 = 集成测试（真实中间件，绑 `verify`）；迭代级 = 纯逻辑单测；mock 只允许纯算法与不可真调的外部引擎。
   - **编码 agent 要写的那一条失败测试**：哪个 seam、复现什么行为/问题、预期红色输出。
   - 同类测试的 prior art。
3. spec 不写具体文件路径和代码片段（会过时）。
4. 完成标准：用户确认 seam 与 spec，落 `.scratch/<feature>/spec.md`。

## 阶段 3：拆票（to-tickets）

1. 按 `references/to-tickets.md` 切 tracer-bullet 纵向切片、声明阻塞边，落 `issues/<NN>-<slug>.md`。
2. 拆完立刻核对 frontier：

```bash
python "$TEAMCTL" frontier --feature-dir <abs>/.scratch/<feature>
```

3. 完成标准：用户确认拆分粒度与阻塞边；frontier 里至少有一个 ready ticket。

## 阶段 4：派发编码 agent

1. 取 frontier：`teamctl frontier --pick`；把 ticket 状态改 `in-progress`。
2. **决定是否 worktree**：多个独立 ticket 要并行、或需要隔离分支时，按 SKILL「并发与 worktree」建 worktree；共享文件/接口的 ticket 串行，直接在集成分支上做。
3. 派发词写 `prompts/round-<N>-coding-prompt.md`，内容包含：
   - **测试先行（只做一条）**：在 spec 约定的 seam 上先写一个能稳定复现问题/验收标准的失败测试；把**红色命令与失败输出**写进 `rounds/round-<N>-coding.md`，再实现到绿色。
   - **硬门槛**：该测试能编译运行 + `mvn -o compile` 退出 0。不要求全量单测、`test-compile`、`mvn verify`。
   - 只列核心行为，不列“必须覆盖 N 条测试”；边界交测试 agent。
   - 产物契约：进度文件 `rounds/round-<N>-coding-progress.md`，收尾写 `prompts/round-<N>-coding.DONE`。
   - 绝对路径；容器已由主 agent 拉起。
4. 启动：`teamctl dispatch --backend <name> --feature-dir <abs> --name round-<N>-coding --workdir <worktree-or-repo> --prompt <abs>`。
5. **回收核查**：先查 DONE 与进度（无 DONE 按中断续跑）；跑 `mvn -o compile` 比对退出码；读 `coding.md` 确认红→绿凭据；`git diff` 对照验收标准；`git status --short` 查是否删了已有测试（有则从 git 恢复）。
6. 编码阶段默认 20–30 分钟上限；超时无 DONE 就停下收编译结果，不再等自测。

## 阶段 5：派发测试 agent

输入 = spec（验收标准 + Testing Decisions）+ 本轮 coding.md + 代码库。派发词写 `prompts/round-<N>-testing-prompt.md`：

- 加载 `adversarial-testing`（方法论）与 `verify-gate`，读 `agent-team/references/testing-agent.md`。
- **你负责让测试跑起来**：编码 agent 只写了 1 条测试，可能 `test-compile` 因接口变更失败；补齐/适配测试是你的职责。
- 先确认编码 agent 的红测试现在稳定通过，再扩展边界/负路径/并发/安全用例。
- 跑 `mvn -o verify`（真实中间件，容器已由主 agent 拉起），再做对抗测试。
- 不改业务代码；发现业务 Bug 只报告。
- 产物契约：进度文件 + `prompts/round-<N>-testing.DONE`。

回收同样先查 DONE 与进度，再读 `test-runs/<日期>-<名称>/report.md` 裁决。

## 阶段 6：裁决报告

裁决分级：**阻塞 Bug 逐条裁决**——核查证据（重跑命令、看行号）、过滤误报，对每条决定修/不修（说明理由）/降级需求（改 spec）；**非阻塞问题只归档**。

裁决前必须做两件事：

1. **主 agent 重跑交付级命令**（`mvn -o verify`，真实中间件），比对退出码与报告是否一致。
2. **双轴审查**（`verify-gate` 及其 `references/code-review.md`）：Standards 轴查仓库标准与代码坏味道，Spec 轴查是否忠实实现 spec/验收标准；两轴分开报，不交叉重排，各限 400 词。风格类不阻塞，安全/逻辑问题进修复流程。

裁决后：

- **有阻塞 Bug 且决定修** → 生成修复清单（来自报告，标注取舍），随轮派回**开发该 ticket 的同一个编码 agent**；修完由**同一个测试 agent** 复测，报告落同一 `test-runs` 会话目录或新目录并引用上一轮。
- **修复升级为正式 ticket 的条件**：超出原 ticket 范围——改 spec、影响其他 ticket、改公共接口。仅修原 ticket 缺陷的，用修复清单，不生成 ticket。
- **通过/仅非阻塞** → ticket 置 `test-passed`（非阻塞问题随 ticket 归档），取下一个 frontier；全部到 `test-passed` 后进入阶段 7。
- **报告不合格**（无证据、不可复现）→ 重派测试 agent 并指明缺什么。
- 每完成 1 个 ticket 向用户报一次进度（一句话 + 报告路径）；全部完成或触发上限时做最终汇报。

## 阶段 7：用户验收与复盘（仅交付模式）

> 原型阶段不做验收包，只做一次演示确认；不要把对话结论或可选的 `prototype.md` 包装成 `READY/MANUAL/ACCEPTANCE`。

1. 所有 ticket 到 `test-passed` 后，按 `references/acceptance.md` + `user-acceptance` 产出渐进式验收包；用户确认后才改 `done`、写关闭记录、提交（commit 带 `[verified]`）。
2. 关闭后按 `references/retro.md` 做 15 分钟复盘，落 `.scratch/<feature>/retro.md`，只提 1–3 条环境改进；通用教训写回 `agent-team` 的 reference。

## Issue 追踪纪律

Issue 是需求与执行状态的可审计账本，不是可随意重写的草稿。

**状态词表（唯一）**：`ready-for-agent` → `in-progress` → `test-passed` → `done`；架构变化只追加 `superseded-by-<NN>`。

1. **状态可更新但必须可见**：每 ticket 头部写 `Status`，主 agent 在派发/裁决后立即更新；下游不得把没有完成状态的 ticket 当“已关闭”。
2. **执行与关闭 append-only**：不重写旧的验收标准、背景、决策；关闭 `done` 时写 `## 关闭记录`（时间、依据报告/round、验证命令与退出码、遗留非阻塞问题、后续 ticket）。
3. **新问题开新账或追加账**：原 ticket 范围内追加 `## Post-closure finding` 并开修复轮；改需求/跨 ticket/公共接口则新建 issue，双向引用。
4. **架构变化只追加 supersede**：加 `Post-closure finding` / `Superseded by <NN>` / `superseded-by-<NN>`，不重写原方案。
5. **验收不自动等于 done**：自动化全绿最多到 `test-passed`；用户验收后才能改 `done`。
6. **证据必须可复核**：链接 `rounds/`、`test-runs/`、`prompts/`、验收包；不写“测试通过”这种无凭据结论。
