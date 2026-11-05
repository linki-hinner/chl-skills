# project-profile（项目事实）

> 本文件只放**项目事实**，不放流程。agent-team 的流程保持通用；换项目时先替换本文件，或让项目根出现 `docs/agents/team.md` 覆盖这里。

## 读取顺序

1. 项目根 `docs/agents/team.md`（若有，优先级最高）
2. 项目根 `AGENTS.md` / `CLAUDE.md` / `CONTEXT.md`
3. 本文件（默认档）

项目文件与本文件冲突时，以项目文件为准；发现本文件过时，改本文件而不是在 SKILL 里打补丁。

## 模板（新项目照此填）

```markdown
# team profile: <项目名>

## 仓库与版本
- 对内 PC：<仓库/目录>；对外 PC：<...>；移动版：<...>
- 共用数据/服务：<...>

## 构建与验证
- 迭代级：<命令>；交付级：<命令>；单测框架与目录：<...>
- 环境变量 / JDK / 包管理器：<...>

## 中间件与数据
- 服务、端口、凭据：<...>
- 集成测试用库 / schema：<...>；数据隔离方式：<...>
- 禁止事项：<例：自建 schema、mock DB 层>

## 测试与验收
- mock 允许范围：<...>
- 验收入口 / 账号 / 浏览器要求：<...>

## 其他硬规则
- <项目特有红线>
```

## 当前默认档：AI快译 / 秒译

### 仓库与版本

同一产品的全部版本都要盘点：对内 PC（`translator_backend`、`translator_web`）、对外 PC（`translator_backend_external`、`translator-web-external`，含 `translator-h5-external`）、移动版（`translator_mob`、`translator-h5`）。它们**共用同一个数据库**；任何版本都可能已有相关能力，未盘点就设计会重造轮子或误判“没有此功能”。

### 构建与验证

- JDK 17：`C:\Program Files\Java\jdk-17`；`JAVA_HOME` 未设置时先设。
- Maven：用 `mvn.cmd`（git-bash 的 POSIX `mvn` 不可用）；本地仓库 `F:\jar`；项目根废弃的 `settings.xml` 不要带 `-s`。
- 迭代级：`mvn -o compile`；单条红/绿测试：`mvn -o -Dtest=<TestClass> test`；交付级：`mvn -o verify`（真实中间件）。
- 单测/集成测试：JUnit + Maven Failsafe；IT 绑 `verify` 阶段。

### 中间件与数据

- 本机 Docker：`docker start mysql redis mq`。
- MySQL 8.4.5：`localhost:3306`，`root / 123456`。
- Redis 7.4：`localhost:6379`，无密码。
- RabbitMQ 3.13.7：`localhost:5672`，管理台 `15672`；持久化卷保留旧密码，**实测 `guest / guest`**，不要按容器 env 猜。
- 集成测试库：对内 `ydzb`、对外 `ydzb_external`（用户定期从生产同步）。
- **禁止自建 schema/表**：SQL 文件与生产 DDL 不同步，自建库必然用落后 DDL；数据隔离用测试专属前缀 + 清理/事务回滚。
- 若必须加表/列：以真实库 `SHOW CREATE TABLE` 为准，禁止手写 DDL。

### 测试规则

- **集成测试是必须，mock 是例外**：Mapper/Service/装配/DB 交互一律打真实中间件。
- mock 只允许：①纯算法（Trie、归一化、纯计算）；②不能真调的外部付费引擎（讯飞/磐智等）。
- 审查 mock 时先问：被 mock 掉的是不是正好是被测行为？是 → 该用例无效。
- 验收（E2E）必须起真实服务打真实 HTTP，覆盖 schema 漂移、存量脏数据、DB 约束。

### 其他硬规则

- 代码在对应主库改；`Workbench\projects\` 只放文档、上线 SQL 与配置。
- 本机旧进程可能抢 MQ、锁 jar、写同一开发库；`verify` 前先查端口与消费者，能停的记录 PID，不能停的用隔离 profile/队列/端口，或停下问用户。
- 源码 UTF-8；PowerShell 5.1 写文件用 .NET `WriteAllText` 无 BOM，不要用 `Set-Content -Encoding UTF8`（带 BOM 会让 Java 编译失败）。
- 应用运行日志是 GBK；复杂 PowerShell 写 `.ps1` 再 `-File` 执行。
- 技能安装目录只由用户同步；agent 只改 `F:\agent-workbench\myskill\` 源文件。
