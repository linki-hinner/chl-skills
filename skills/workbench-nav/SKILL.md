---
name: workbench-nav
description: 工作台（F:\Workbench）导航：任何 agent 开工前查地图、守红线、避开本机环境坑。
---

# workbench-nav

工作台是这台机器的办公工作区，**`F:\Workbench\workbench.md` 是唯一入口和总地图**。任何 agent——不管跑在 Hermes、codex 还是别的 CLI 里——在本机干活的第一步都是读它。**先查地图再动手**：位置、红线、环境坑都写在地图里，凭记忆或猜测动手是本工作台明令禁止的。

## 何时使用

- 任何 agent 在本机开始任务前：定位项目、文档、代码库的位置。
- 需要读写文档、查项目资料、找配置文件时。
- 不确定某个目录是什么、能不能动时。

**不要用于**：替代项目内的 AGENTS.md / CONTEXT.md（那是项目级规则，本 skill 只管工作台层的导航）

## 流程

1. **读总地图。** 读 `F:\Workbench\workbench.md`。完成标准：知道目标在哪个目录、属于哪个项目、沿途有没有 🔒 标记的敏感文件。
2. **读本机环境速查（本 skill 下方「本机环境」节）。** 构建、测试、联调前先过一遍：JDK/Maven 姿势、docker 中间件容器及凭据、废弃配置。完成标准：知道本任务要不要起容器、用哪套命令跑构建。
3. **读项目地图。** 涉及代码仓库时读对应详细地图（如 AI快译：`F:\Workbench\projects\ai-translate\miaoyi.md`，含各仓库定位、分支、接口地址、环境要点）。完成标准：知道目标仓库的定位与注意事项。
4. **读仓库规则。** 进入代码仓库前读其根目录的 CLAUDE.md / AGENTS.md 与 CONTEXT.md（含各仓库「本机环境速查」节与领域术语，如 `F:\miaoyi\translator_backend_external\AGENTS.md` 的 SQL 只追加约定）。完成标准：能复述与本任务相关的项目约定；仓库速查节与本 skill 冲突时以仓库节为准（更具体）。
5. **按文档链产出。** 产出物落 multi-agent-workflow 约定的 `.scratch/<feature>/` 文档链位置，不另造平行目录。

## 目录约定

| 位置 | 是什么 |
|---|---|
| `F:\Workbench\` | 工作台：文档、项目工作区（**不是代码主库**） |
| `F:\miaoyi\` | AI快译主代码区（约 140G，仓库清单见 miaoyi.md） |
| `F:\nl2sql\` | NL2SQL 主代码库 |
| `F:\myskill\` | agent 的 skill 项目目录 |
| `F:\jar\` | Maven 本地仓库（1.4G，本机 mvn 默认仓库） |
| `F:\Workbench\projects\<名称>\` | 各项目的工作区（文档、上线 SQL、配置） |
| `F:\Workbench\archive\` | 归档区（只移入不删除） |

## AI 快译前后端对应关系（找前端/后端先看这里）

| 后端仓库（F:\miaoyi\） | 前端仓库（F:\miaoyi\） | 说明 |
|---|---|---|
| `translator_mob` | **`translator-h5`** | AI快译对内版移动端：translator-h5 是 translator_mob 的前端（Vue3+Vite）。用户 2026-10-16 指定。 |
| `translator_backend_external` | `translator-web-external` | 对外 PC 端：前端含术语库管理页面体系（src/views/term/） |
| `translator_backend` | `translator_web` | 对外后端本体 + 对应前端 |

> 前后端同名规律不成立（mob ↔ h5、backend_external ↔ web-external），别按名字猜；拿不准先回这张表。

## 规则

- **删除、批量移动、改项目结构 → 必须先问用户**，得到明确许可再动手。
- 新项目/新文档建在 `F:\Workbench\projects\<名称>\`，禁止在桌面新建。
- 移动/归档文件后必须同步更新 workbench.md。
- **代码在主库改**（如 `F:\miaoyi\`），工作台 `projects\` 下放文档与配置——两边不要搞混，也不要把构建产物、测试脚本写进工作台文档区。
- 本机环境坑（跑构建前必看）：
  - git-bash 里 POSIX 版 `mvn` 脚本不可用（MSYS 路径问题），一律走 `mvn.cmd`。
  - `JAVA_HOME` 应指向 `C:\Program Files\Java\jdk-17`；环境变量未设时先设置再构建。
  - `translator_backend_external` 根目录的 settings.xml 已废弃，mvn 不带 `-s`，本地仓库走 `F:\jar`。
  - 本地联调起后端前先 `docker start mysql redis mq`。

## 本机环境（必读速查）

### 构建工具链

| 项 | 值 |
|---|---|
| JDK 17 | `C:\Program Files\Java\jdk-17`（JAVA_HOME 可能未设，PowerShell 先 `$env:JAVA_HOME='C:\Program Files\Java\jdk-17'`） |
| JDK 1.8 | `C:\Program Files\Java\jdk1.8.0_202`（老项目用，新项目一律 17） |
| Maven 3.9.6 | `F:\utils\apache-maven-3.9.6`，git-bash 只能用 `mvn.cmd`（POSIX mvn 不可用） |
| Maven 本地仓库 | `F:\jar`（全局 conf/settings.xml 配置；项目根目录的 settings.xml 若标记废弃则不带 `-s` 无视之） |
| Node | 22.x 已装 |

### 本地中间件（Docker 容器，平时 Exited，用时启动）

启动命令：`docker start mysql redis mq`

| 容器 | 服务 | 连接 | 凭据 |
|---|---|---|---|
| `mysql` | MySQL | `localhost:3306` | root / `123456` |
| `redis` | Redis | `localhost:6379` | 无密码 |
| `mq` | RabbitMQ | AMQP `localhost:5672`，管理台 `http://localhost:15672` | 账号密码同为 `123456`（用户名密码相同） |

> 各项目 application-dev.yml / application-uat.yml 里的连接信息即指向这些容器；**不要为配合本机测试而改配置文件**——profile 机制已就位，缺什么在测试里 mock。单元测试（JUnit5+Mockito 纯单测）不需要起容器；启动级验证（起应用、MQ 消费、连库）才需要先 `docker start`。

### 编码与文件坑

- **PowerShell `ReadAllText` 不带 Encoding 参数 = 按 ANSI/GBK 读 UTF-8 文件**：读到的中文是乱码，后续 `.Replace($old,$new)` 的 old 串永远匹配不上，**且 Replace 匹配失败是静默的**——命令"succeeded"、mtime 更新、内容没变。
- **PowerShell here-string（bash heredoc 传入）内部是 LF，而源文件是 CRLF**：`$content.Replace($old,$new)` 的 old/new 串里全是 `\n`，对 CRLF 文件匹配失败——同样静默。这是 round-3 ticket 02 代码全部丢失的根因（两处 Replace 均未生效，codex 自述"完成"实为幻觉）。
- **铁律**：①对源码文件做文本替换不用 PowerShell Replace——直接用完整重写（写整个新文件内容）或 python/sed；②任何写文件动作后**必须读回文件 grep 新内容**确认真的写入了，不能只看命令成功；③ Replace 零命中要当失败处理（写脚本时判断 `$c.Contains($old)`，False 即报错退出）。
- 源码 UTF-8；写文件用 `[System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($false))`（无 BOM）——`Set-Content -Encoding UTF8` 带 BOM 会导致 Java 编译失败。
- 应用运行日志文件是 GBK，排查日志注意编码。
- PowerShell 内联命令过长会被 bash 转义搞乱：复杂 PowerShell 逻辑写成 `.ps1` 脚本文件再用 `-File` 执行。
