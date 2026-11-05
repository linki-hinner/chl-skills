---
name: verify-gate
description: AI 交付前的机械验证门禁：测试先行凭据、构建即门禁、凭据核查、双轴独立审查，agent 不自证清白。
---

# verify-gate

核心：**用机器可复核的命令替代 agent 的自我报告**。任何 agent 宣称“完成”之前，必须过四关：红→绿凭据、构建命令全绿、凭据可复跑、双轴独立审查。**agent 不自证清白**——自述“已完成、测试通过”不构成证据。

测试方法论（零信任、测试种类、脚本与报告）以 `adversarial-testing` 为准；本 skill 只管门禁。

## 何时使用

- 编码 agent 完成一个 ticket、宣称“做完”之前（迭代级）。
- 测试 agent 出具报告前，确认被测代码至少构建通过。
- 主 agent 裁决 ticket 达到 `test-passed` 前，复核编码/测试凭据（交付级）。
- 任何 agent 即将 commit / push 之前。

**不要用于**：纯文档改动、spec/tickets 编辑、用户明确说“跳过验证”。

## 测试先行凭据（2026-11-05 用户决定）

- **bug 修复**：先写一个稳定复现原问题的测试，确认它在修复前**必定失败**；把红色命令与输出记进 `rounds/round-<N>-coding.md`，再改到绿。
- **新功能**：在 spec 约定的 seam 上先写 1 条失败验收测试，再实现到绿。
- 编码 agent **只做 1 条**（本 ticket 的核心行为/回归）；全量边界矩阵交测试 agent，避免把红绿循环拖成瓶颈。
- 凭据 = 红输出 + 绿输出 + 命令 + 退出码。没有红证据，就无法证明改前/改后差异，按未完成处理。
- 测试必须能在 `test-compile` 下编译运行；只写一个永远 red 的测试不算交付。

## 验证命令

**原则：检查只定义在构建配置一处**（`pom.xml` / `package.json` 等），所有人跑同一条命令；不要为单次任务在命令行手拼参数。

**分层铁律**：集成测试是必须，mock 是例外。Mapper/Service/装配/DB 交互一律打真实中间件；mock 只保留给①纯算法（Trie/归一化/纯计算）②不能真调的外部付费引擎。审查 mock 时先问：被 mock 掉的是不是正好是被测行为？是 → 该用例无效。

**环境前置**：交付级验证需要本机中间件，先 `docker start mysql redis mq`；端口与凭据以 agent-team 的 `references/project-profile.md` 为准。容器存活是交付级门禁第 0 步，起不来先报环境问题，不跳过。

| 栈 | 迭代级（秒~分钟，无需容器） | 交付级（每 ticket，需中间件） |
|---|---|---|
| Java/Maven | `mvn compile` + 1 条红→绿测试 | `mvn verify`（IT 绑 verify + 静态分析） |
| Node/前端 | `npm run build` | build + lint + 集成测试，全部进 `package.json` |
| Python | 相关模块 pytest | 全量 pytest（含集成）+ ruff/mypy |

**数据隔离**：连项目开发库（见 agent-team 的 `references/project-profile.md`），用测试专属数据 + BeforeEach/AfterEach 清理或事务回滚；禁止自建 schema 或手写 DDL。

## 真实库保真铁律

**禁止集成测试自建表。** 项目 SQL 文件与生产 DDL 长期不同步，自建库必然用落后 DDL，产生“全绿但错误”的结果（2026-10-19 实证：IT 手写 `varchar(64) DEFAULT NULL`，真实库是 `NOT NULL`，130/130 全绿，一上真实库就 500）。

- IT 连**本机已建好的开发库**（用户定期从生产同步），这是最接近真实的 schema。
- 数据污染用**数据隔离**解决，不用“换假 schema”解决。
- 必须加表/列时，以真实库 `SHOW CREATE TABLE` 为准，禁止手写 DDL。
- 验收必须起真实服务打真实 HTTP，覆盖自动化测试的环境盲区：schema 漂移、存量脏数据、DB 约束。

## 流程

1. **迭代级自查（编码 agent，每次改完）**：跑本栈迭代级命令与 1 条红→绿测试；失败就地修，不带病进下一轮。完成标准：exit 0 + 红绿凭据。
2. **交付级门禁（编码 agent，宣称完成前）**：确认容器存活，跑交付级命令。完成标准：exit 0，且命令与关键输出（退出码、容器确认）写进 `rounds/round-<N>-coding.md`。
3. **凭据核查（主 agent，裁决时）**：亲自重跑交付级命令，比对退出码；`git diff` 对照 ticket 验收标准；确认测试真实存在、红测试没有在修复后被删。完成标准：重跑一致、diff 覆盖验收标准。
4. **双轴独立审查（主 agent，裁决时）**：读 [references/code-review.md](references/code-review.md)。Standards 轴查仓库标准与代码坏味道，Spec 轴查是否忠实实现 spec；两轴分开报、不交叉重排，各限 400 词。风格类只记录，安全/逻辑问题进修复清单。
5. **通过后提交（用户确认交付后）**：commit 带 `[verified]` 前缀；没有该前缀的 commit 不应出现在主干。

## 存量基线（baseline）

- 老项目静态分析**禁止裸奔全量拦截**（第一次跑就会卡死迭代）。
- 第一次全量扫描生成基线（如 SpotBugs 的 `spotbugs-exclude.xml`）锁定存量；门禁只对**新增/改动**报错。
- 基线文件进 git，每次有意清偿一批时手动缩减并单独提交。

## 规则

- **agent 不自证清白**：完成证据 = 命令 + 退出码 + 输出，第三方可复跑。
- **构建即门禁**：想跳过检查 = 想跳过编译；“我记得它是好的”不算数。
- **快慢分离**：迭代级只放秒~分钟级检查；分钟级以上只放交付级，不打断节奏。
- **风格不阻塞**：只有安全、逻辑、新增静态分析高危才进修复流程；风格类归档。
- **重试上限 2 次**：同一条验证命令失败后最多就地重试 2 次；仍失败就停下如实上报。ticket 级修复轮次由 agent-team 管（默认 3 轮）。
- **验证前查运行中的服务**：旧进程可能锁 jar、抢 MQ、写同一开发库；先查端口与消费者，能停的记录 PID，不能停的用隔离 profile/队列/端口，或停下问用户。
- 本机 Maven：一律 `mvn.cmd`，`JAVA_HOME` 指向 JDK 17；废弃的 `settings.xml` 不带 `-s`。

## 目录约定

- 凭据落 `.scratch/<feature>/rounds/round-<N>-coding.md`（命令、红/绿输出、退出码）。
- 基线文件放项目根或构建配置同目录，进 git。
- 不新增平行目录；一切衔接 `agent-team` 的 `.scratch/<feature>/` 约定。
