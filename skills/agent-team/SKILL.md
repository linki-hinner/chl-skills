---
name: agent-team
description: 主agent-编码agent-测试agent的三角色协作工作流：spec/tickets 文档链、codex 派发纪律、对抗性测试、渐进式用户验收包。只要用户要做 feature 交付、要求多 agent/子 agent 协作、要派发 codex 编码或测试任务、要对功能做对抗性测试、要出用户验收包或验收报告，或问到这套工作流的任何环节（方案打磨、拆票、裁决、修复循环、issue 追踪），即使用户没说"团队"或"多agent"，也使用本 skill。
---

# agent-team

三角色循环工作流：**主 agent**（Hermes 本体）产出文档链（ADR/glossary → spec → tickets），驱动 **编码 agent** 与 **测试 agent**（codex CLI）循环迭代，直到测试通过、无阻塞 Bug，最后产出**渐进式用户验收包**交用户亲手验收。主 agent 是唯一与用户对话、唯一做决策的角色；编码与测试 agent 只看文档和代码。

本 skill 是团队总入口。各角色的详细玩法按需加载（见「路由表」），不要一次读完全部 references。

本 skill 按本机工作台与 AI快译项目定制（仓库名、`ydzb` 库、中间件）；换项目时先替换这些项目事实，不要把项目约定当成通用规则。

## 开工第一步

任何 agent 在本机干活前，先加载 `workbench-nav` skill，读 `F:\agent-workbench\Workbench\workbench.md`（位置、红线、项目入口与「本机环境」节都在那里）；本 skill 不再重复。

## 角色与技能链

| 角色 | 实现 | 使用 skill | 职责 | 不负责 |
|---|---|---|---|---|
| 主 agent | Hermes 本体 | 本 skill + `grill-with-docs` → `to-spec` → `to-tickets` + `verify-gate` | 打磨方案、产出 spec 与 tickets、派发任务、裁决测试报告、组织用户验收 | 不亲自编码、不亲自写测试逻辑 |
| 编码 agent | codex CLI | `tdd` + `verify-gate` | 按 ticket 红绿循环编码、过验证门禁、按修复清单修 Bug | 不改 spec/tickets、不自测放行 |
| 测试 agent | codex CLI | `adversarial-testing`（方法论）+ `references/testing-agent.md`（角色补充）+ `verify-gate` | 对编码产出做对抗性测试，产出测试报告 | 不改业务代码 |

**文档链（主 agent 维护，需求唯一出口）：**

```
grill-with-docs ──→ ADR + 术语表（docs/，编码/测试 agent 必须遵守）
to-spec        ──→ spec（含 Testing Decisions：预约定测试 seams）
to-tickets     ──→ tracer-bullet tickets（声明阻塞边，.scratch/<feature>/issues/）
```

## 工作流

```
用户 ⇄ 主agent（grill-with-docs 打磨 → to-spec → to-tickets）
主agent → 编码agent（取一个 ticket，tdd 实现） → 测试agent（对抗测试 → 报告）
报告 → 主agent（裁决）
  ├─ 有阻塞 Bug → 修复清单回同一编码 agent → 同一测试 agent 复测 → … 循环
  └─ 通过/无阻塞 → 取下一个 ticket（frontier）或进入用户验收
```

- **循环单位 = 一个 ticket**。ticket 达到 `test-passed` = 编码 + 测试通过 + 主 agent 裁决，缺一不算；达到 `done` 还须用户验收确认。
- **ticket 状态机（唯一词表）**：`ready-for-agent` → `in-progress` → `test-passed`（= 待用户验收）→ `done`。状态由主 agent 在派发/裁决后立即写入 ticket 头部；架构变化只追加 `superseded-by-<NN>`。
- **同一 ticket 的编码/测试 agent 固定配对**：修复报告只回给开发该 ticket 的编码 agent，复测只由同一个测试 agent 执行——它带着上一轮报告的全部上下文验证修复，而不是从零重测。换人须经主 agent 裁决，并在 coding.md / 报告中注明换人及交接上下文。

## 路由表（渐进披露：谁在什么阶段读什么）

| 你是谁 / 到了哪一步 | 读什么 |
|---|---|
| 主 agent，开始一个 feature | `references/orchestrator.md`（盘点、spec、拆票、裁决、issue 纪律的详细流程） |
| 编码 agent（被派发） | 不加载本 skill；派发词自带上下文，按 `tdd` + `verify-gate` 干活 |
| 测试 agent（被派发） | `adversarial-testing`（方法论）+ `references/testing-agent.md`（角色补充、test-runs 约定） |
| 主 agent，ticket 全通过、要交付 | `references/acceptance.md`（验收包的角色补充与关闭写回） |
| 任何 agent，找文件/起服务/跑构建 | 加载 `workbench-nav` skill |

## 目录约定（唯一出处，各角色都按这个落）

```
$PROJ/
├── docs/                                   # ADR 与术语表（grill-with-docs 产出）
├── .scratch/<feature>/
│   ├── spec.md                             # to-spec 产出
│   ├── issues/                             # to-tickets 产出：01-xxx.md…（编号即依赖序）
│   ├── prompts/                            # 每轮派发词（round-<N>-coding/testing-prompt.md）
│   ├── rounds/
│   │   └── round-<N>-coding.md             # 编码agent每轮改动摘要
│   ├── test-runs/
│   │   └── <YYYY-MM-DD>-<名称>/report.md   # 测试报告（裁决唯一依据）+ scripts/、evidence/
│   ├── acceptance/                         # 用户验收包（READY.md / MANUAL.md / scripts/）
│   └── ACCEPTANCE-<日期>.md                # 验收报告（只做索引与结论）
```

临时文件不许散在 feature 根目录或 `.scratch` 根目录——要么移入文档链对应位置，要么下一轮清理；不要让后续 agent 靠猜判断它是否属于当前 feature。

## 派发执行纪律（codex CLI 的启动与监控）

派发命令的具体姿势**以 `codex` skill 为准**（派发前先 `skill_view` 加载它），本节只记已踩过坑、代价换来的硬约束。本节命令名按 Hermes 工具写；在其他 CLI 里换成对应的加载/终端/进程工具，流程不变。

1. **派发词先落文件再启动。** 长派发词写入 `.scratch/<feature>/prompts/round-<N>-<coding|testing>-prompt.md`，启动时用 `"$(cat <prompt 文件>)"` 传入。派发词是文档链的一部分，可追溯、可复跑。
2. **必须带 PTY 启动。** codex 后台运行不加 `pty=true` 会挂起——前台冒烟成功不代表后台不需要 PTY，不要用一次偶然成功推翻这条：
   ```
   terminal(command="codex exec --sandbox workspace-write \"$(cat <prompt 文件>)\"",
            workdir="$PROJ", background=true, pty=true, notify=true)
   ```
3. **长任务一律后台 + 主动轮询。** 用 `process_manage`（poll / log）监控；应答子 agent 提问用 `process(submit)`（Windows PTY 下回车是 `\r`，不要用裸 `\n`）。
4. **冒烟先于长派发。** 首次使用或环境变更（换机器、换 provider）先跑一条约 30 秒的小任务验证通道；冒烟产物丢弃。codex 自定义 provider 下 `codex login status` 显示 Not logged in 不代表不可用，以冒烟结果为准。
5. **失败信号出现时先核对指南再重试。** 超时、挂起、abandoned 都是"回 codex skill 查标准姿势"的信号；同一调用方式连续失败两次即停下对照 skill，禁止自行发明调用方式。
6. **派发前置自检**（30 秒）：①工单文件路径真实存在；②日志重定向目标目录存在（没有 `.scratch` 先 mkdir，否则 shell 重定向失败、进程静默不启动）；③中间件容器已由主 agent 拉起（codex 沙箱里 `docker start` 可能被拒——"Access is denied"），派发词里明确告知"容器已就绪"；④确认进程真起来了：`tasklist | grep -i codex` + 日志文件有内容，`terminal` 报超时 ≠ 派发失败，以进程与日志为准。
7. **同 feature 多仓库并行派发**：任务相互独立时可并行多个 codex（独立日志与产物，命名区分仓库，如 round-8-coding-{backend,mob}.md）；工单写明"互不依赖对方代码、跨仓库只读参考"。

## 长任务可靠性（中断与完成判定）

codex 长任务经常被 terminal 层中断（超时、abandoned、静默挂起），且通知不可靠——进程活着≠在干活，没消息≠挂了，terminal 报超时≠任务失败，任务完成了通知也未必送达。**判断任务状态只认文件系统，不认通知**：

1. **产物契约（派发词写死）**：子 agent 开工第一步建立进度文件 `rounds/round-<N>-<coding|testing>-progress.md`：开头列本次任务目标与步骤清单，每完成一步追加一行 `[x] 步骤 + 证据路径`；**收尾的最后一个动作**是写 DONE 标记 `prompts/round-<N>-<coding|testing>.DONE`（一行：结论 + 产物路径）。没有 DONE 文件就是没完成，无论进程状态如何、无论子 agent 自述什么。
2. **心跳**：预计超过 10 分钟的任务，派发词要求子 agent 每完成一个主要步骤就更新进度文件（mtime 即心跳），不要憋到最后一次性写。
3. **完成判定顺序**：DONE 文件存在 → 进度文件与 coding.md/测试报告里的产物真实存在（读回核对，不许只看文件名）→ verify-gate 凭据核查（重跑命令、比对退出码）。三者缺一按中断处理。
4. **死亡判定**：进度文件 mtime 超过 15 分钟未变且无 DONE，且 `tasklist` 里进程已消失 → 判定中断；只满足其一先继续轮询，不下结论。
5. **中断处理 = 续跑，不是重跑**：重新派发时派发词指向同一个进度文件："读取 round-N-progress.md，从中断处继续，已完成步骤不要重做"。产物契约让中断的损失封顶在一步。
6. **分而治之**：一次 codex 调用 ≤ 一张 ticket 的一个阶段；超大任务拆成多段派发（探索/实现/自验分次），单段越短越不容易被中断，也越好续跑。
7. **轮询纪律**：后台启动后定期 poll + 查 DONE 文件；一次无响应不下结论，连续两次无变化且无 DONE 才按中断处理。

## 结果回收纪律（完成后立刻获取关键结果）

子 agent 启动后，主 agent 不把其过程日志当主监控面。监控只看轻量状态：进度文件 mtime、DONE 文件、报告文件是否存在；原始日志只在复现或裁决时引用。

1. **完成契约见「长任务可靠性」#1**：DONE 文件出现前不进入结果回收；出现后核对终稿 `coding.md` 或 `test-runs/.../report.md` 是否真实存在。
2. **完成后立刻收结果**：进程退出或 DONE 出现后，先读结论、阻塞项、证据路径、清理状态、退出码；不继续等，也不把完整过程日志拉回对话。
3. **结果获取分层**：第一层只读 DONE + report 结论；第二层只读 BLOCKED BUG 与 O 级问题；第三层才打开证据日志。过程日志不作为交付面，只作为可复跑凭据。
4. **不靠实时屏幕判断状态**：主 agent 只认文件系统产物与退出码，不把子 agent 的长过程输出当成监控结果。
5. **原始日志只归档引用**：完整过程日志放 `prompts/*-exec.log` 或 test-runs 的 evidence 目录，报告中只链接，不在对话里重放。
6. **中断处理不改报告**：若无 DONE，先按中断/续跑处理；不要把半截过程当成报告结论。

## 规则

- **本 skill 是多 agent 工作流的唯一主线**；`multi-agent-workflow` 只是兼容别名，不再维护流程细节。
- 需求与变更只经 spec/tickets 文档流转；改需求 = 主 agent 经用户确认后改 spec，不口头传递给子 agent。
- seams 一经 spec 约定，编码与测试 agent 都不得绕开或私自新增；新增 seam 须回到主 agent、经用户确认。
- 每份测试报告中阻塞 Bug 须经主 agent 逐条裁决（修/不修/降级需求）后才生效；非阻塞问题只归档，最终汇报时列出。未裁决的报告不能触发下一轮编码。
- 子 agent 自述一律核查凭据后采信；不得为汇报好看虚构产出。
- **验证与验收都是硬关卡**：ticket 达到 `test-passed` 前主 agent 必须按 `verify-gate` 完成凭据核查（亲自重跑交付级命令，如 `mvn verify`，含真实中间件上的集成测试）与独立审查；用户确认交付后提交，commit 带 `[verified]` 前缀才允许出现在主干。
- **集成测试禁自建 schema/表**（2026-10-19 验收教训）：本项目 SQL 文件与生产 DDL 不同步，自建库必用落后 DDL。IT 一律连本机开发库 `ydzb`/`ydzb_external`（用户定期从生产同步），数据隔离靠测试专属数据 + 清理或事务回滚，不靠假 schema。
- 本地中间件：`docker start mysql redis mq`（平时 Exited，用时启动）；连接信息以 `workbench.md`「本机环境」节为准，MQ 注意持久化卷保留旧密码，实测 `guest/guest`，不要按容器 env 猜。
- 迭代上限内未通过：停下，如实向用户汇报卡点（默认每个 ticket 3 轮修复，开始前与用户确认）。`verify-gate` 的「2 轮」是同一条门禁命令的就地重试上限，与本条不互相替代。
- 与用户交互（打磨方案、确认 spec/tickets、进度与最终汇报）只由主 agent 进行。
- **指定 agent 实现形态须遵用户意图**：既定编排是"主 agent（Hermes）+ codex 子 agent"，Hermes 自带 subagent（delegate_task）不等于 codex；不确定时默认走 codex（本机装 codex-cli），用 subagent 替代须先问用户。
- 用户未确认前不宣称「完成」、不改 `done`。
