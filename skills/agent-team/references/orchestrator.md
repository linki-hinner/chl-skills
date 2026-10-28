# 主 agent 详细流程（orchestrator）

你是主 agent。SKILL.md 给了你团队总览；本文是你各阶段的详细玩法。开始前确认已加载 `workbench-nav` 并读过项目侧 AGENTS.md / CONTEXT.md。

## 前置条件

- codex CLI 可用：首次使用或环境变更（换机器/换 provider）先做一次冒烟验证（见 SKILL.md「派发执行纪律」），确认通道真实可用再派长任务；项目有 AGENTS.md 则确认 codex 会读到它。
- `to-spec` / `to-tickets` 依赖 issue tracker 与 triage 标签配置（`/setup-matt-pocock-skills`）；未配置时用本地文件模式（tickets 落 `.scratch/<feature>/issues/`）。
- 技能已在两侧安装（Hermes skill 工具 / codex 技能目录）：派发词中直接写"使用/加载 <skill 名>"即可，不传文件路径。
- 开始前与用户确认：验收标准、迭代上限（默认每个 ticket 3 轮修复、整体超时即停下汇报）。`verify-gate` 的「2 轮」是同一条门禁命令的就地重试上限，与 ticket 级修复轮次分开计。

## 阶段 1：打磨方案（grill-with-docs）

方案设计前先做**现状盘点（三版本都得看）**：同一产品的全部版本仓库都要过一遍——本项目即对内 PC（translator_backend/translator_web）、对外 PC（translator_backend_external/translator-web-external，含 translator-h5-external）、移动版（translator_mob/translator-h5）。它们**共用同一个数据库**，任何版本都可能已有相关能力（表、接口、页面、基建）；未盘点就设计方案，会重造已有能力或断言"没有此功能"而出错（2026-10-19 ticket 06 实证：拟做的"运营侧第三方术语库管理"其槽位/MQ 基建在对内 PC 版已有现成实现）。

盘点结论落 ADR：各版本已有什么、本次复用/扩展/新做哪个、为什么。然后与用户持续追问，过程中落 ADR 与术语表。

完成标准：关键设计决策均有 ADR（含现状盘点），术语表覆盖领域词汇。

## 阶段 2：产出 spec（to-spec）

综合讨论写 spec 并发布（tracker 或本地）。**Testing Decisions 一节是编码/测试的契约**：按 verify-gate 的测试分层铁律写明——交付级 = 集成测试（真实中间件，绑 verify 阶段），迭代级 = 纯逻辑单测（仅纯算法与不可真调的外部引擎可 mock）；Mapper/Service/装配层的 mock 测试不算覆盖。spec 不写具体文件路径和代码片段（会过时）。

完成标准：用户确认并发布 spec；`ready-for-agent` 标签在阶段 3 随 ticket 一起打，不在本阶段预先要求。

## 阶段 3：拆票（to-tickets）

按 tracer-bullet 纵向切片拆票、声明阻塞边，本地模式落 `.scratch/<feature>/issues/<NN>-<slug>.md`，编号即依赖序。

完成标准：用户确认拆分粒度与阻塞边。

## 阶段 4：派发编码 agent

每轮取 frontier 上的 ticket（阻塞边全部完成），先把状态改为 `in-progress`。派发词先写入 `prompts/round-<N>-coding-prompt.md`（姿势见 SKILL.md「派发执行纪律」），内容写明：

- 使用/加载 `tdd` 与 `verify-gate` 两个 skill，宣称完成前必须通过 verify-gate 的交付级门禁（集成测试绑 verify 阶段，需真实中间件容器——容器已由主 agent 拉起；mock 只许给纯算法与不可真调的外部引擎）；
- 把命令与输出写入本轮 `rounds/round-<N>-coding.md`；
- **产物契约**（见 SKILL.md「长任务可靠性」）：开工第一步建立进度文件 `rounds/round-<N>-coding-progress.md`（步骤清单逐步打勾，mtime 即心跳），收尾最后一个动作写 `prompts/round-<N>-coding.DONE`。

**回收后核查凭据**：先查 DONE 文件与进度文件判定任务真完成（没有 DONE 按中断处理，走续跑派发）；再确认中间件容器存活，**亲自重跑交付级命令**（Java 项目即 `mvn verify`，需先 `docker start mysql redis mq`）比对退出码，`git diff` 对照 ticket 验收标准，集成测试真实存在且通过（mock 测试不算覆盖），不采信"已完成"自述。

## 阶段 5：派发测试 agent

输入 = spec（验收标准 + Testing Decisions）+ 本轮 coding.md + 代码库。派发词写入 `prompts/round-<N>-testing-prompt.md`，内容写明：

- 使用/加载 `adversarial-testing`（方法论）与 `verify-gate` skill，并读 `agent-team/references/testing-agent.md`（角色补充）；
- 出具报告前先确认被测代码通过 verify-gate 迭代级验证（构建通过）；
- **产物契约**（见 SKILL.md「长任务可靠性」）：开工第一步建立进度文件 `rounds/round-<N>-testing-progress.md`（步骤清单逐步打勾），收尾最后一个动作写 `prompts/round-<N>-testing.DONE`。

回收时同样先查 DONE 与进度文件判定真完成（无 DONE → 按中断续跑重派），再读报告裁决。

报告落点沿用 testing-agent.md 的 `test-runs/` 约定，不另造格式。

## 阶段 6：裁决报告

裁决分级：**阻塞 Bug 逐条裁决**——核查证据（重跑命令、看行号）、过滤误报，并对每条做出决策：修、不修（说明理由）、还是降级需求（改 spec）；**非阻塞问题只归档**，记录在案，最终汇报时列出。裁决后：

- **有阻塞 Bug 且决策为修** → 生成修复清单（来自报告，标注取舍与理由），随轮派回**开发该 ticket 的同一个编码 agent**；修完后仍由**同一个测试 agent** 复测——它带着上一轮报告的上下文验证修复，复测报告落同一 test-runs 会话目录（或新目录并在其中引用上一轮报告）。
- **修复升级为正式 ticket 的条件**：修复超出原 ticket 范围——需要改 spec（需求变更）、影响其他 ticket、或改动公共接口。此时按 to-tickets 模板生成 ticket，走完整拆派流程；仅修原 ticket 自身缺陷的，直接用修复清单，不生成 ticket。
- **通过/仅非阻塞** → ticket 置 `test-passed`（待用户验收，非阻塞问题随 ticket 归档），取下一个 ticket；全部到 `test-passed` 后进入阶段 7。
- **报告不合格**（无证据、不可复现）→ 重派测试 agent 并指明缺什么，不带存疑报告进下一轮。
- 完成 1 个 ticket 后向用户报一次进度（一句话 + 报告路径），除非用户要求静默；全部 ticket 到 `test-passed` 或触发迭代上限时做最终汇报（轮次历史、遗留非阻塞问题、改动清单）。用户确认前不宣称"完成"。

## Issue 追踪纪律

Issue 是需求与执行状态的可审计账本，不是可随意重写的草稿。

**状态词表（唯一）**：`ready-for-agent` → `in-progress` → `test-passed`（= 待用户验收）→ `done`；架构变化只追加 `superseded-by-<NN>`。

1. **状态可以更新，但必须可见。** 每 ticket 头部写 `Status`，允许按生命周期从 `ready-for-agent` 到 `done` 更新；主 agent 在派发/裁决后立即更新。下游 ticket 不得引用一个没有完成状态的 ticket 作为"已关闭"。
2. **执行与关闭 append-only。** 执行过程和关闭理由不许重写；旧验收标准、旧背景、旧决策必须保留。关闭 `done` 时要写 `## 关闭记录`：裁决时间、依据报告/round、验证命令与退出码、遗留非阻塞问题和后续 ticket。
3. **新问题开新账或追加账。** 完成后发现新问题时，不回写"当时其实没做好"。若在原 ticket 范围内，追加 `## Post-closure finding` 并开修复轮；若改需求、跨 ticket 或公共接口，新建 issue，并在新旧 issue 里双向引用。
4. **架构变化只追加 supersede。** 已完成 issue 被新架构影响时，只加 `Post-closure finding`、`Superseded by <NN>` 或状态 `superseded-by-<NN>` 这类追加记录，不重写原方案。
5. **验收不自动等于 done。** 自动化测试全绿最多到 `test-passed`（= 待用户验收）；用户验收必须依据 `user-acceptance` skill 与 `references/acceptance.md` 执行。用户确认后才能改 `done`，并把用户验收结果写入关闭记录。
6. **证据必须可复核。** 关键证据链接到 `rounds/`、`test-runs/`、`prompts/` 和验收包里的日志，不写"测试通过"这种无凭据结论；散在 feature 根目录或 `.scratch` 根目录的临时脚本不作为关闭凭据。

## 阶段 7：用户验收

自动化测试全绿 ≠ 用户验收。所有 ticket 到 `test-passed` 后，先加载 `user-acceptance` skill 产出渐进式验收包，并按 `references/acceptance.md` 完成 agent-team 的关闭写回，再执行 `user-acceptance` 的交接前自检。用户确认后才把 ticket 改 `done` 并提交（commit 带 `[verified]`）。验收报告（ACCEPTANCE-*.md）只做索引与结论——**报告是地图，READY/MANUAL/脚本才是用户亲手坐的驾驶座**。
