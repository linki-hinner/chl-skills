---
name: background-task-watch
description: 用 automation 定时看守小时级的后台长任务：先启动任务，再建一个整点触发的 automation，把「完成 / 卡死 / 正常 / 其它」四分支判断写死在 prompt 里，每小时自动检查一次、正常只回一行、完成即自删。当用户说“每小时看一次”“定时检查”“盯着这个任务”“跑完了告诉我”“后台跑着，多久能好”，或需要无人值守跑几小时到一天的作业（批量下载、补对象、编译、爬取、数据迁移）时使用。不是 while+sleep 轮询，也不写常驻守护进程。
---

# background-task-watch

小时级后台任务的标准看守方式。核心不是“定时器”，而是**把判断逻辑提前写死**，让每小时被唤醒的那次检查不会自由发挥。

## 何时使用

适用：

- 任务本身要跑几小时以上，不能一直占着会话等（工具超时会杀进程，人也不想守）
- 用户会离开，但希望“跑完了告诉我”“卡住了就拉起来”
- 任务有明确的可观测产物：日志、pid 文件、输出目录、临时包

不适用：

- 分钟级任务 —— 直接 `Start-Process` + 稍后 `Get-Process` 看一眼就行
- 需要实时告警的生产监控 —— 用真正的监控系统，别拿 agent 会话当告警通道
- 任务本身没有断点续跑能力 —— 先解决可恢复性，再谈看守

## 一句话做法

```js
await tools.automation.create({
  name: "watch-<job>",
  trigger: { type: "cron", cron: "0 * * * *" },        // 每小时整点
  action: {
    type: "prompt",
    prompt: "定时检查：<任务名>……（四分支清单，见 §2）",
    to: { session: SessionId }
  }
});
```

调度器由 harness 持久化，会话空闲、进程重启都不丢；触发时是**往本会话投一条 prompt** 把 agent 唤醒，不是执行一段无人值守脚本。

`SessionId` 取当前会话：

```powershell
$env:OPENCODE_SESSION_ID        # ses_xxxx
```

> 不确定 `to` 是否生效时，先建一个 `{ type: "at", at: "in 2 minutes" }` 的一次性任务试投，确认消息落进本会话再改成 cron。

## 为什么是 prompt 而不是 code / shell

| action | 触发后发生什么 | 适合 |
|---|---|---|
| `prompt` | 模型被唤醒，能读上下文、能改主意、能汇报 | **默认选这个**：判断、汇总、必要时重启 |
| `code` | 无模型的 JS，跑 `tools.*`，输出有 32KB 上限 | 纯机械检查、必须零 token 的场景 |
| `shell` | 跑固定命令，超时就停，不会转后台 | 写指标、发通知，不涉及判断 |

长任务看守需要“看情况决定要不要重启、要不要收尾、怎么汇报”，所以用 `prompt`。

## 1. 先让任务可观测

看守脚本能看到的只有三样东西，启动任务时就要准备好：

1. **日志**：只追加，每完成一个单元写一行（含时间、进度、成功/失败、原因）
2. **pid 文件**：`Start-Process -PassThru` 拿到的 PID 写进 `<job>.pid`
3. **产物**：输出目录 / 临时包目录，用 mtime + 总大小判断是否还在动

启动方式必须是**脱离当前进程**的：

```powershell
$p = Start-Process -FilePath python -ArgumentList $script `
      -RedirectStandardOutput $log -RedirectStandardError $err `
      -WindowStyle Hidden -PassThru
$p.Id | Set-Content $pidFile
```

不要用 `&` / `Start-Job`：前者被工具超时连带杀掉，后者随会话结束消失。

## 2. prompt 里必须写死的四分支

模板见 `references/prompt-template.md`。骨架：

```text
定时检查：<任务名>（<脚本>，pid 见 <pidfile>）。
只做以下判断，不要重启其他任务、不要动 git 分支、不要 commit/push：
1) 读 <log> 最后 20 行与文件修改时间；
2) 若日志出现 <成功标记> 或 <结束标记>：核对最终产物与剩余缺口，向用户汇报，
   并用 automation 删除本定时任务（name=<name>）；
3) 若日志超过 <N> 分钟没有更新：确认进程是否还在；若已退出或卡死，
   清理残留后重新用 Start-Process 启动，并在汇报中说明重启原因；
4) 其他情况：只回一行当前阶段/进度/剩余数，不要展开。
```

四个设计点，缺一个就会出问题：

- **禁止项写进 prompt**：不许碰分支、不许 commit/push、不许重启无关任务。被唤醒的“未来的我”只会看到这条消息，不写就不会知道。
- **完成分支自带收尾**：核对产物 + 汇报 + 删自己。不写就会留下每小时空转的僵尸任务。
- **正常分支限一行**：否则每次检查都展开成一篇分析，成本是 24 倍。
- **重启有前置条件**：“超过 N 分钟没更新”**且**“进程已退出/卡死”，避免把慢任务当死任务。

## 3. 卡死判定：三个证据，不能只看日志 mtime

| 证据 | 命令 | 说明 |
|---|---|---|
| 日志 mtime | `(Get-Item $log).LastWriteTime` | 只是线索，不是结论 |
| 主进程 + 子进程 | `Get-Process -Id $pid` / `Get-CimInstance Win32_Process` | 主进程活着但无子进程 = 可能在等锁 / 死循环 |
| 产物是否在增长 | 输出目录 `tmp_*` 的 mtime 与总大小 | **最硬的证据**：字节还在写就是活着 |

**阈值公式**（真实踩过的坑）：

```
日志最长静默 ≈ 单步硬超时 × 每几步才写一行
```

例：单对象 900 秒、每 10 个对象写一行 → 最坏 **45 分钟**没有任何新行。若按 25 分钟判卡死，会误杀正常任务并重复启动第二份。

因此判定顺序是：

1. 有结束标记 → 结束，别管进程
2. 主进程已消失 → 真死，清理后重启
3. 日志与产物都超过阈值 → 疑似卡死，先看子进程和网络连接，再动手
4. 否则 → 正常，一行汇报

## 4. 检查脚本

`references/check-template.ps1` 是一个可直接复用的只读探针：**只输出事实**，把 `STATE` 算成 `DONE / GAPS / MISSING / DEAD / STALE / RUNNING`，由 prompt 决定动作。

```powershell
powershell -NoProfile -File .\check-template.ps1 `
  -Log   F:\...\job.log `
  -PidFile F:\...\job.pid `
  -ProgressDir F:\...\repo\.git\objects\pack -ProgressFilter 'tmp_*' `
  -StaleMinutes 25 -DonePatterns 'ALL DONE','FINISHED' -GapPatterns 'FINISHED WITH GAPS'
```

输出示例：

```text
STATE=RUNNING
LOG_AGE_MIN=11.9
PID_ALIVE=1
CHILD_PROCS=2
PROGRESS_FILES=3
PROGRESS_LATEST_AGE_MIN=1.2
TAIL_START
2026-11-27 13:39:12 === final pass 2 end: ok=4
...
TAIL_END
```

## 5. 收尾：独立复核，不信进程自报

任务自己打印的 `RESULT` 只作参考。结束时要重做一遍独立统计：

- 重新枚举本地/输出侧的真实集合，和任务的目标清单求差集
- 跑一次硬校验（`git fsck`、checksum、构建、行数），记录退出码
- 清理残留（临时包、锁文件、半成品），记下释放了多少空间
- `automation.delete({ id })`，再 `automation.list()` 确认没有残留
- 更新状态文档：最终数字、剩余项、失败原因、下次怎么续跑
- 向用户汇报：完成度、缺口清单、影响面（哪些能力不受影响）

## 6. 反模式

1. **`while + sleep` 轮询**：被工具超时杀掉，会话结束就没了；白天还占着一个工具槽。
2. **`Start-Job` / `&` 起后台**：随会话退出消失，日志也收不全。
3. **高频检查（<10 分钟）**：噪音大、成本高、对小时级任务没有信息增量。整点一次足够。
4. **prompt 不写分支**：每次唤醒都重新推理“我该干嘛”，迟早出现误操作。
5. **完成不自删**：留下永久空转任务，几周后没人知道它为什么还在。
6. **用 `code` action 做需要判断的事**：它没有模型，只能跑固定逻辑。
7. **把 automation 当监控告警**：它按小时轮询、投递到会话，不具备分级告警和值班语义。

## 7. automation API 速查

| 项 | 取值 |
|---|---|
| 触发 | `{type:"at", at:"2026-11-30T09:00"}` / `{type:"every", every:"2 hours"}` / `{type:"cron", cron:"0 * * * *"}` / `{type:"event", server, event}` |
| 时区 | 可选 `tz`，默认本机时区（本机 `China Standard Time`） |
| 动作 | `prompt`（`to.session` / `to.subagent`）、`code`（`input={state,now,runs,args}`，返回 `{state?,done?,send?}`）、`shell` |
| 过期 | `expires`，给任务加天然上限，避免忘了删 |
| 查询 | `automation.list()` → **`{now, automations:[...]}`，是对象不是数组** |
| 删除 | `automation.delete({id})` → `{id, removed}` |
| 状态 | `active` / `paused` / `done`，附 `nextDueAt`、`runCount`、`lastOutcome` |

坑：

- `list()` 返回值先取 `.automations` 再用 `map`，否则 `TypeError`。
- `code` action 每次运行最多 `send` 一次；被拒的 send 不提交 state。
- `shell` action 到超时会被停掉，**不会**转后台 —— 长命令不要放 shell action。
- 任务名带 `watch-` / `<项目>-<作业>` 前缀，方便 `list()` 里认人；id 同步记到状态文档。

## 8. 实战案例：lingxi 历史 blob 补齐

- 作业：`py-run-all.py` 分批 `git fetch` 21359 个历史 blob，跑了约 15 小时、跨夜
- 看守：`cron: "0 * * * *"` + 四分支 prompt，日志 `<job>.log`、pid `<job>.pid`、产物 `.git/objects/pack/tmp_*`
- 关键时刻：
  - 单对象 900 秒、每 10 个写一行 → 出现过 **39 分钟日志无更新**，靠“子进程 + tmp_pack 在增长”判定为正常，没有误重启
  - 第 2 轮兜底跑完自动结束，最后一次检查走完成分支：独立统计 21305/21359、`git fsck` 退出码 0、清 405 个临时包（3.6 GB）、删 automation
  - 全程只读 + 明确禁止项，没有发生误分支、误提交、误重启
- 结论：这套结构能把“人类不在场”的风险压到很低，代价是每小时一次很小的检查。
