---
name: multi-agent-workflow
description: 主agent-编码agent-测试agent循环的多agent工作流，以 spec/tickets/测试报告文档为交接。
---

# multi-agent-workflow

三角色循环工作流：**主 agent**（Hermes 本体）用既有的方案打磨与拆票 skill 产出文档链（ADR/glossary → spec → tickets），然后驱动 **编码 agent**（codex，按 tdd skill 工作）与 **测试 agent**（codex，按 adversarial-testing skill 工作）循环迭代，直到测试通过、无阻塞 Bug，才向用户汇报。主 agent 是唯一与用户对话、唯一做决策的角色；编码与测试 agent 只看文档和代码。

## 角色与技能链

| 角色 | 实现 | 使用 skill | 职责 | 不负责 |
|---|---|---|---|---|
| 主 agent | Hermes 本体 | `grill-with-docs` → `to-spec` → `to-tickets` + `verify-gate`（裁决核查） | 打磨方案、产出 spec 与 tickets、派发任务、裁决测试报告、向用户汇报 | 不亲自编码、不亲自写测试逻辑 |
| 编码 agent | codex CLI | `tdd` + `verify-gate` | 按 ticket 红绿循环编码、过验证门禁、按修复清单修 Bug | 不改 spec/tickets、不自测放行 |
| 测试 agent | codex CLI | `adversarial-testing` + `verify-gate` | 对编码产出做对抗性测试，产出测试报告 | 不改业务代码 |

**文档链（主 agent 维护，需求唯一出口）：**

```
grill-with-docs ──→ ADR + 术语表（docs/，编码/测试 agent 必须遵守）
to-spec        ──→ spec（含 Testing Decisions：预约定测试 seams）
to-tickets     ──→ tracer-bullet tickets（声明阻塞边，.scratch/<feature>/issues/）
```

## 工作流

```
用户 ⇄ 主agent（grill-with-docs 打磨 → to-spec → to-tickets）
主agent → 编码agent（取一个 ticket，tdd 实现） → 测试agent（adversarial-testing → 报告）
报告 → 主agent（裁决）
  ├─ 有阻塞 Bug → 生成修复 ticket → 编码agent → 测试agent → … 循环
  └─ 通过/无阻塞 → 取下一个 ticket（frontier）或汇报用户
```

**循环单位 = 一个 ticket**（无阻塞边的一批可合并为一轮）。ticket 完成 = 编码 + 测试通过 + 主 agent 裁决，缺一不算。

**同一个 ticket 的开发与测试 agent 固定配对。** 主 agent 为每个 ticket 指定一个编码 agent 和一个测试 agent，修复循环不换人：测试报告回给开发该 ticket 的那个编码 agent 修改，修改完再交回**同一个**测试 agent 复测——它带着上一轮报告的全部上下文（测过什么、怎么测的、Bug 细节），能验证修复而不是从零重测。复测通过这个 ticket 才关闭；更换任何一侧都须经主 agent 裁决（如配对 agent 不可用），且要在 coding.md / 报告中注明换人及交接上下文。

## 前置条件

- codex CLI 可用：**首次使用或环境变更（换机器/换 provider）先做一次冒烟验证**（见「派发执行纪律」），确认派发通道真实可用后再派长任务；项目有 AGENTS.md 则确认 codex 会读到它。
- `to-spec` / `to-tickets` 依赖 issue tracker 与 triage 标签配置（`/setup-matt-pocock-skills`）；未配置时用本地文件模式（tickets 落 `.scratch/<feature>/issues/`）。
- 技能已在两侧安装（Hermes skill 工具 / codex 技能目录）：派发词中直接写"使用/加载 <skill 名>"即可，不传文件路径。
- 开始前与用户确认：验收标准、迭代上限（默认每个 ticket 3 轮修复、整体超时即停下汇报）。

## 流程

1. **打磨方案（grill-with-docs）。** 方案设计前先做**现状盘点（三版本都得看）**：同一产品的全部版本仓库都要过一遍——本项目即对内 PC（translator_backend/translator_web）、对外 PC（backend_external/translator-web-external）、移动版（translator_mob/translator-h5）。它们**共用同一个数据库**，任何版本都可能已有相关能力（表、接口、页面、基建）；未盘点就设计方案，会重造已有能力或断言"没有此功能"而出错（2026-10-19 ticket 06 实证：拟做的"运营侧第三方术语库管理"其槽位/MQ 基建在对内 PC 版已有现成实现）。盘点结论落 ADR：各版本已有什么、本次复用/扩展/新做哪个、为什么。然后与用户持续追问，过程中落 ADR 与术语表。完成标准：关键设计决策均有 ADR（含现状盘点），术语表覆盖领域词汇。

2. **产出 spec（to-spec）。** 综合讨论写 spec 并发布（tracker 或本地）。**Testing Decisions 一节是编码/测试的契约**：按 verify-gate 的测试分层铁律写明——交付级 = 集成测试（真实中间件，绑 verify 阶段），迭代级 = 纯逻辑单测（仅纯算法与不可真调的外部引擎可 mock）；Mapper/Service/装配层的 mock 测试不算覆盖。spec 不写具体文件路径和代码片段（会过时）。完成标准：用户确认 spec，ticket 已打 `ready-for-agent`。

3. **拆票（to-tickets）。** 按 tracer-bullet 纵向切片拆票、声明阻塞边，本地模式落 `.scratch/<feature>/issues/<NN>-<slug>.md`，编号即依赖序。完成标准：用户确认拆分粒度与阻塞边。

4. **派发编码 agent。** 每轮取 frontier 上的 ticket（阻塞边全部完成）：

   ```
   codex exec --sandbox workspace-write "<派发词文件内容>"

   派发词先写入 .scratch/<feature>/prompts/round-<N>-coding-prompt.md，再以其内容启动（写法与启动姿势见「派发执行纪律」）。
   派发词中写明：使用/加载 tdd 与 verify-gate 两个 skill，宣称完成前必须通过 verify-gate 的交付级门禁（集成测试绑 verify 阶段，需真实中间件容器：docker start mysql redis mq；mock 只许给纯算法与不可真调的外部引擎）并把命令与输出写入本轮 coding.md。
   ```

   回收后主 agent 核查凭据（按 verify-gate 凭据核查）：确认中间件容器存活后**亲自重跑交付级命令**（Java 项目即 `mvn verify`，需先 `docker start mysql redis mq`）比对退出码，`git diff` 对照 ticket 验收标准，集成测试真实存在且通过（mock 测试不算覆盖），不采信"已完成"自述。

5. **派发测试 agent。** 输入 = spec（验收标准 + Testing Decisions）+ 本轮 coding.md + 代码库：

   ```
   codex exec --sandbox workspace-write "<派发词文件内容>"

   派发词先写入 .scratch/<feature>/prompts/round-<N>-testing-prompt.md，再以其内容启动（写法与启动姿势见「派发执行纪律」）。
   派发词中写明：使用/加载 adversarial-testing 与 verify-gate 两个 skill，出具报告前先确认被测代码通过 verify-gate 迭代级验证（构建通过）。
   ```

   报告落点沿用 adversarial-testing 自己的 `test-runs/` 约定，不另造格式。

6. **主 agent 裁决报告。** 裁决分级：**阻塞 Bug 逐条裁决**——核查证据（重跑命令、看行号）、过滤误报，并对每条做出决策：修、不修（说明理由）、还是降级需求（改 spec）；**非阻塞问题只归档**，记录在案，不进入裁决流程，最终汇报时列出。裁决后：
   - **有阻塞 Bug 且决策为修** → 由主 agent 生成修复清单（来自报告，标注取舍与理由），随轮派回**开发该 ticket 的同一个编码 agent** 修改；修完后回到第 5 步，仍由**同一个测试 agent** 复测——它带着上一轮报告的上下文验证修复，复测报告落同一 test-runs 会话目录（或新目录并在其中引用上一轮报告）。
   - **修复升级为正式 ticket 的条件**：修复超出原 ticket 范围——需要改 spec（需求变更）、影响其他 ticket、或改动公共接口。此时按 to-tickets 模板生成 ticket，走完整拆派流程；仅修原 ticket 自身缺陷的，直接用修复清单，不生成 ticket。
   - **通过/仅非阻塞** → 该 ticket 关闭（非阻塞问题随 ticket 归档），取下一个 ticket。
   - **报告不合格**（无证据、不可复现）→ 重派测试 agent 并指明缺什么，不带存疑报告进下一轮。
   - 完成 1 个 ticket 后向用户报一次进度（一句话 + 报告路径），除非用户要求静默；全部 ticket 完成或触发迭代上限时做最终汇报（轮次历史、遗留非阻塞问题、改动清单）。用户确认前不宣称"完成"。

## 派发执行纪律（codex CLI 的启动与监控）

派发命令的具体姿势**以 Hermes 的 `codex` skill 为准**（先 `skill_view` 加载它），本节只记已踩过坑、代价换来的硬约束：

1. **派发词先落文件再启动。** 长派发词（含必读文件、验收清单、收尾要求）不内联在命令行里；写入 `.scratch/<feature>/prompts/round-<N>-<coding|testing>-prompt.md`，启动时用 `"$(cat <prompt 文件>)"` 传入。派发词是文档链的一部分，可追溯、可复跑。
2. **必须带 PTY 启动。** codex 是交互式终端程序，后台运行不加 `pty=true` 会挂起（表现为长时间无输出、超时或 abandoned）——前台冒烟成功不代表后台不需要 PTY，不要用一次偶然成功推翻这条。正确姿势：
   ```
   terminal(command="codex exec --sandbox workspace-write \"$(cat <prompt 文件>)\"",
            workdir="$PROJ", background=true, pty=true, notify=true)
   ```
3. **长任务一律后台 + 主动轮询。** 用 `process_manage`（poll / log）监控，不要前台等待长任务、也不要盲等；需要应答子 agent 提问时用 `process(submit)`（Windows PTY 下回车是 `\r`，不要用裸 `\n`）。
4. **冒烟先于长派发。** 首次使用或环境变更（换机器、换 provider/认证方式）时，先用一条约 30 秒的小任务验证通道可用；冒烟产物丢弃，不进文档链。codex 走自定义 provider（config.toml 内嵌 bearer token、`requires_openai_auth = false`）时 `codex login status` 显示 Not logged in 不代表不可用，以冒烟结果为准。
5. **失败信号出现时先核对指南再重试。** 超时、挂起、abandoned、harness 报错，都是"回 skill 查标准姿势"的信号，不是"换个姿势再猜一次"的信号；连续在同一调用方式上失败两次即停下对照 codex skill，禁止绕过 skill 自行发明调用方式。

## 目录约定

```
$PROJ/
├── docs/                                   # ADR 与术语表（grill-with-docs 产出）
├── .scratch/<feature>/
│   ├── spec.md                             # to-spec 产出（tracker 模式则为链接）
│   ├── issues/                             # to-tickets 产出：01-xxx.md, 02-xxx.md…
│   ├── prompts/                            # 每轮派发词（round-<N>-coding/testing-prompt.md，文档链一部分）
│   ├── rounds/
│   │   └── round-<N>-coding.md             # 编码agent每轮改动摘要
│   └── test-runs/                          # adversarial-testing 产出
│       └── <YYYY-MM-DD>-<名称>/report.md   # 测试报告（每轮一份，裁决唯一依据）
│   └── ACCEPTANCE-<日期>.md                # 验收报告（验收流程见「用户验收」节）
│   └── acceptance/                         # 用户验收包（验收脚本+操作手册，见「用户验收」节）
```

## Issue 追踪纪律

Issue 是需求与执行状态的可审计账本，不是可随意重写的草稿。

1. **状态可以更新，但必须可见。** 每 ticket 头部写 `Status`，允许按生命周期从 `ready-for-agent` 到 `done` 更新；主 agent 裁决后立即更新。下游 ticket 不得引用一个没有完成状态的 ticket 作为“已关闭”。
2. **执行与关闭 append-only。** 执行过程和关闭理由不许重写；旧验收标准、旧背景、旧决策必须保留。关闭 `done` 时要写 `## 关闭记录`：裁决时间、依据报告/round、验证命令与退出码、遗留非阻塞问题和后续 ticket。
3. **新问题开新账或追加账。** 完成后发现新问题时，不回写“当时其实没做好”。若在原 ticket 范围内，追加 `## Post-closure finding` 并开修复轮；若改需求、跨 ticket 或公共接口，新建 issue，并在新旧 issue 里双向引用。
4. **架构变化只追加 supersede。** 已完成 issue 被新架构影响时，只加 `Post-closure finding`、`Superseded by <NN>` 或状态 `superseded by <NN>` 这类追加记录，不重写原方案。
5. **验收不自动等于 done。** 自动化测试全绿最多到 `test-passed / pending-user-acceptance`；用户验收必须依据 `user-acceptance` 执行。用户确认后才能改 `done`，并把用户验收结果写入关闭记录。
6. **证据必须可复核。** 关键证据链接到 `rounds/`、`test-runs/`、`prompts/` 和验收包里的日志，不写“测试通过”这种无凭据结论；散在 feature 根目录或 `.scratch` 根目录的临时脚本不作为关闭凭据。

## 规则

- 同一 ticket 的开发与测试 agent 固定配对，修复循环中报告只回给配对的编码 agent、复测只由配对的测试 agent 执行；换人须经主 agent 裁决并注明交接上下文。
- 需求与变更只经 spec/tickets 文档流转；改需求 = 主 agent 经用户确认后改 spec，不口头传递给子 agent。
- seams 一经 spec 约定，编码与测试 agent 都不得绕开或私自新增；新增 seam 须回到主 agent、经用户确认。
- 每份测试报告中阻塞 Bug 须经主 agent 逐条裁决（修/不修/降级需求）后才生效；非阻塞问题归档不裁决。未裁决的报告不能触发下一轮编码。
- 子 agent 自述一律核查凭据后采信；不得为汇报好看虚构产出。
- **验证与验收都是硬关卡**：ticket 关闭前主 agent 必须按 verify-gate 完成凭据核查（重跑交付级命令 `mvn verify`，含真实中间件上的集成测试）与独立审查；commit 带 `[verified]` 前缀才允许出现在主干。用户验收一律按 user-acceptance 产出、组织和执行。
- **集成测试禁自建表**（2026-10-19 验收教训）：本项目 SQL 文件与生产 DDL 不同步，自建库必用落后 DDL。IT 一律连本机开发库 `ydzb`/`ydzb_external`（用户定期从生产同步），数据隔离靠测试专属数据+清理，不靠假 schema；详见 verify-gate「真实库保真铁律」。
- 迭代上限内未通过：停下，如实向用户汇报卡点。
- 与用户交互（打磨方案、确认 spec/tickets、进度与最终汇报）只由主 agent 进行。
- 派发 codex 前**必须先加载 `codex` skill 并按其执行**（`skill_view(name='codex')`）；匹配任务而不加载 skill、凭记忆重试失败调用，是已被验证会浪费整轮工作的做法（见「派发执行纪律」）。
- **指定 agent 实现形态须遵用户意图**：用户的既定编排是"主 agent（Hermes）+ codex 编码 agent"，Hermes 自带 subagent（delegate_task）不等于 codex；派发编码/测试 agent 前若不确定用哪种，按本 skill 默认走 codex（本机装 codex-cli）。用 subagent 替代须先问用户。
- **派发前置自检**（一轮派发前 30 秒）：①工单文件路径真实存在；②日志重定向目标目录存在（目标仓库没有 `.scratch` 时先 mkdir，否则 shell 重定向失败、进程静默不启动）；③中间件容器已由主 agent 拉起（codex 沙箱里 `docker start` 可能因权限被拒——"Access is denied"），派发词里明确告知"容器已就绪"；④确认进程真起来了：`tasklist | grep -i codex` + 日志文件有内容，`terminal` 报超时不等于派发失败，以进程与日志为准。
- **同 feature 多仓库并行派发**：任务相互独立时可并行多个 codex（各自独立日志与产物文件，命名区分仓库，如 round-8-coding-{backend,mob}.md）；工单中写明"互不依赖对方代码、跨仓库只读参考"，避免互等或互改。

## 用户验收（需求闭环的最后一关）

**自动化测试全绿 ≠ 用户验收。** agent 跑的测试是 agent 视角；用户要有掌控感——亲自启动服务、亲自跑流程、亲自 debug 看实现细节。所以每个 feature 交付时，主 agent 除了验收报告，还必须按 `user-acceptance` 产出**渐进式用户验收包**（`.scratch/<feature>/acceptance/`），并把服务、环境、账号先准备好：

1. **`READY.md` 快验入口**：一屏内写明服务已启动、URL、账号、最短步骤和一键成功路径脚本。用户先看它即可验收；不要先抛环境细节。
2. **`MANUAL.md` 分层手册**：先放最短成功流程；观察点（MQ/DB/Redis）、详细脚本、异常路径、启动重启、debug 入口、清理步骤放在后续章节。
3. **可复跑脚本**：快验目录只放一个成功路径脚本；详验目录的分步脚本可覆盖成功、状态/权限异常、输入异常、基础设施副作用，逐个独立可跑并打印请求/响应原文。
4. **观察点清单**：每步对应的 MQ 管理台/Redis/MySQL 里该看什么、预期值是什么，让用户能在基础设施层亲自确认，而不是只看 HTTP 响应。
5. **debug 入口**：告诉用户关键类/方法/行号（如 GlossaryManageServiceImpl.createGlossary）、本机 IDE 远程调试或本地起服务的姿势，用户想看细节时能直接下断点。
6. 验收报告（ACCEPTANCE-*.md）只做索引与结论：做了什么、结果如何、遗留什么——**报告是地图，READY/MANUAL/脚本才是用户亲手坐的驾驶座**。
