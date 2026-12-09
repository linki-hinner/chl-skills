# P0 设计：agent-team 契约 v2（run 账本 + 机器门禁 + 关闭闭环）

> 状态：**设计稿，待用户确认后实施**。
> 目标读者：实施者（主 agent 或人）。
> 依据：`agent-team/SKILL.md`、`references/orchestrator.md`、`scripts/teamctl.py`，以及真实运行记录
> `Workbench/projects/ai-translate/.scratch/maf-document-translate/`（4 ticket / 11 次 teamctl 记账 / 23 次真实执行 / 0 次 retro）。

---

## 0. 一句话

把「DONE 文件存在 = 完成」换成「**run 有 ID、结果有 schema、凭据由宿主产生、关闭要过命令**」，
让「轮次上限」「固定配对」「不得删除已有测试」「用户验收后才 done」从提示词规则变成**可执行检查**。

---

## 1. 目标与非目标

### 目标（P0 必须做到）

| # | 目标 | 可验证结果 |
|---|---|---|
| G1 | 每次派发有结构化身份 `(ticket, round, role, attempt)` | `teamctl list` 输出带四元组；乱序/超轮次被拒 |
| G2 | 完成判定有 schema，缺凭据即 `invalid` | `collect --verify` 对缺 gate 的 run 返回非 0 且状态 `invalid` |
| G3 | 编译/测试凭据由 teamctl 执行并记账 | `gate` 生成 `evidence/*.receipt.json`，含命令、退出码、HEAD |
| G4 | 关闭/`done` 只能由命令完成，且强制复盘 | `close` 缺 retro/缺 receipt/仍有 invalid 时拒绝并列出原因 |
| G5 | 人可读的总览自动生成 | `INDEX.md` 一行一个 run + 每 ticket 轮次/失败原因/耗时汇总 |
| G6 | 向后兼容，不破坏现有 `.scratch` | 旧目录仍可 `status`/`collect`；v2 同时写 v1 路径镜像 |

### 非目标（明确不做，避免 P0 膨胀）

- 不做实时事件流 / WebSocket 推送（troupe 的 `subagent_status` 体验留到 P1）
- 不做 HMAC 签名凭据（见 §9「已知限制」）
- 不做嵌套 sub-agent（`maxDepth`）——只在 meta 里预留 `parentRunId`
- 不改 `frontier` 的解析语义
- 不重写 `teamctl.py` 的进程监管逻辑，只在其上包一层

---

## 2. 代码结构（遵守本 skill 自己的 <800 行约定）

`teamctl.py` 已 1,600+ 行，**不再往里堆**。新增包，`teamctl.py` 只做 CLI 接线：

```
scripts/
├── teamctl.py            # CLI 入口（+~150 行：新子命令接线）
├── tclib/
│   ├── __init__.py
│   ├── runid.py          # 四元组解析/生成/校验（~120 行）
│   ├── layout.py         # v2 目录 + v1 镜像路径（~150 行）
│   ├── contract.py       # result.json 读取与校验（~220 行）
│   ├── gates.py          # gate 执执行 + receipt（~180 行）
│   ├── index.py          # INDEX.md 渲染（~140 行）
│   └── close.py          # 关闭门禁（~160 行）
└── selftest_teamctl.py   # 补 ~250 行（见 §10）
```

依赖方向：`teamctl.py → tclib.*`，`tclib` 之间只允许 `layout ← contract ← gates`，禁止反向 import（避免循环）。
**每个 tclib 模块配 sibling 测试** `tclib/tests/test_<name>.py`，用 `python -m pytest` 或纯 assert 脚本（与现有 selftest 风格一致，不引入新依赖）。

---

## 3. run 身份

### 3.1 命名规则（唯一）

```
<runId> = t<NN>-r<RR>-<role>-a<A>
```

| 段 | 取值 | 说明 |
|---|---|---|
| `t<NN>` | `t00`–`t99` | ticket 编号；`t00` 表示 feature 级（grill/spec/review/accept） |
| `r<RR>` | `1`–`99` | 修复轮次；**同一 ticket 的同一轮内只允许换 attempt** |
| `role` | `coding｜testing｜review｜accept｜grill` | P0 实装前两个，其余保留 |
| `a<A>` | `1`–`9` | 同一 `(ticket, round, role)` 下的第 A 次尝试 |

正则（`runid.py` 唯一出处）：

```python
RUN_ID_RE = re.compile(r"^(t\d{2})-r(\d{1,2})-(coding|testing|review|accept|grill)-a([1-9])$")
```

示例：`t02-r1-coding-a2`、`t04-r2-testing-a1`、`t00-r1-review-a1`。

### 3.2 三条机械规则

1. **单调性**：新建 run 时，`attempt` 必须等于同 `(ticket, round, role)` 已存在最大 attempt + 1；否则拒绝（EXIT_CONFLICT=11）。
2. **轮次上限**：`attempt > 3` 时拒绝，除非 `--allow-attempt-overflow <理由>`；理由写入 meta（EXIT_LIMIT=14）。这条把「ticket 级修复默认 3 轮」落到代码。
3. **固定配对**：`meta.parentRunId` 指向被修复的那个 run；`collect --verify` 检查修复链上 `backend` 是否与首轮一致，不一致仅**警告**（P0 不硬拦，因为真实记录里 fix 轮本来就是手工跑的）。

### 3.3 兼容旧名

`dispatch --name <自由名>` 仍可用，但：

- `meta.schema = 1`、`meta.legacy = true`
- 不参与单调性/轮次检查
- `status` 打印 `legacy` 标记并提示改为 runId

---

## 4. 目录布局

### 4.1 v2 规范位置（canonical）

```
.scratch/<feature>/
├── runs/
│   └── t02-r1-coding-a2/
│       ├── meta.json
│       ├── prompt.md
│       ├── progress.md
│       ├── log.txt                 # 原 exec.log
│       ├── result.json             # 新增，见 §6
│       └── evidence/
│           ├── red.log
│           ├── red.receipt.json
│           ├── green.log
│           ├── green.receipt.json
│           └── verify.log / verify.receipt.json
├── INDEX.md                        # 生成，见 §8
├── issues/ spec.md acceptance/     # 不变
└── (v1 镜像, 见 4.2)
```

### 4.2 v1 镜像（保留一个版本）

为不破坏现有习惯和外部脚本，v2 写 run 目录的同时**复制**到旧路径：

| v2 | v1 镜像 |
|---|---|
| `runs/<id>/prompt.md` | `prompts/<id>-prompt.md` |
| `runs/<id>/prompt.md`（DONE 由 worker 写，见下） | `prompts/<id>.DONE` |
| `runs/<id>/log.txt` | `prompts/<id>.exec.log` |
| `runs/<id>/progress.md` | `rounds/<id>-progress.md` |
| `runs/<id>/meta.json` | `rounds/<id>-meta.json` |

**worker 仍只写 v1 的 `.DONE/.BLOCKED/progress`**（不改 backend 协议），由 teamctl 在 settle 时把它们搬到 run 目录并生成 `result.json` 骨架（见 §6.3）。

`--legacy-layout` 开关：只写 v1 路径，用于紧急回退。

### 4.3 patch 路径长度（Windows 约束）

`F:\agent-workbench\Workbench\projects\ai-translate\.scratch\maf-document-translate\runs\t02-r1-coding-a2\evidence\green.receipt.json`
约 150 字符，安全。规则：**evidence 文件名 ≤ 12 字符**（`red/green/verify/stale`），run 目录不嵌套过深。

---

## 5. meta.json v2

保留全部 v1 扁平字段（`name/backend/state/pid/exit_code/...`），新增：

```json
{
  "schema": 2,
  "runId": "t02-r1-coding-a2",
  "ticket": "02",
  "round": 1,
  "role": "coding",
  "attempt": 2,
  "legacy": false,
  "parentRunId": "t02-r1-coding-a1",
  "feature": "maf-document-translate",
  "worktree": {
    "path": "F:\\...\\translator_backend",
    "branch": "teamctl/t02",
    "base": "dev"
  },
  "limits": {
    "wallClockSec": 1800,
    "heartbeatSec": 900,
    "stopGraceSec": 5
  },
  "settle": null,
  "gateReceipts": [],
  "usage": { "tokens": null, "durationMs": null }
}
```

`settle` 一旦非空不可再改（§7）。`worktree` 为 `null` 表示直接在主仓/集成分支工作。

---

## 6. result.json 契约

### 6.1 位置与所有权

- 路径：`runs/<runId>/result.json`
- **由 worker 写**（它是唯一知道红/绿测试 id 和改动清单的角色）
- **由 teamctl 校验**（`collect --verify`），校验失败 → `settle.state = "invalid"`

### 6.2 schema

```jsonc
{
  "schema": 2,
  "runId": "t02-r1-coding-a2",
  "ticket": "02",
  "role": "coding",
  "state": "done",              // done | blocked | failed
  "outcome": "implemented",     // implemented | fixed | verified | reported | no_change
  "gates": {
    "red":     { "receipt": "evidence/red.receipt.json",     "expect": "fail" },
    "green":   { "receipt": "evidence/green.receipt.json",   "expect": "pass" },
    "compile": { "receipt": "evidence/compile.receipt.json", "expect": "pass" },
    "verify":  { "receipt": "evidence/verify.receipt.json",  "expect": "pass" }
  },
  "filesChanged": ["src/main/java/.../X.java"],
  "deletedTests": [],
  "blocked": [
    { "question": "...", "needs": "user", "evidence": "evidence/x.log" }
  ],
  "report": "test-runs/2026-11-19-maf-pc/report.md",   // testing/review 必填
  "review": { "axis": ["standards", "spec"], "reviewerRunId": "t00-r1-review-a1" },
  "notes": "自由文本，≤2000 字",
  "usage": { "backend": "opencode", "session": "...", "durationMs": 812000 }
}
```

### 6.3 校验规则（`contract.py`，按 role 取必需集）

| role | 必需 gates | 其他必需 |
|---|---|---|
| `coding` | `red`, `compile` | — |
| `coding` 且 `outcome in {implemented, fixed}` | 再加 `green` | — |
| `testing` | `verify` | `report` |
| `review` | — | `report`, `review.axis` 两项，`review.reviewerRunId != 本 run` |

逐条判定（任一失败 → `invalid`，并写 `invalidReasons[]` 进 meta）：

1. `runId` 与 meta 一致；`ticket`/`role` 一致。
2. 每个必需 gate：receipt 文件存在 → 解析成功 → `receipt.ok == true` → `receipt.expect == 期望` → `receipt.headSha == 当前 HEAD`（或 `receipt.dirty == true` 且用户传了 `--allow-dirty`）。
3. `deletedTests` 非空 → invalid，除非 `--allow-deleted-tests <理由>`（理由进 meta）。
4. `report` 路径存在且非空（testing/review）。
5. `state == "done"` 但有 `blocked` 非空 → invalid（自相矛盾）。
6. 自由文本字段长度上限（notes 2000，question 500），超限截断并警告。

> **注意**：`red` 的 receipt 是「预期失败」的凭据，`ok = (expect=="fail" && exit!=0)`，不是「命令成功」。

---

## 7. 状态机

### 7.1 状态集

```
运行态：queued → starting → running ⇄ needs_input → stopping → settled
                                              └──────────────┘
settle 出路：done | blocked | failed | cancelled | invalid
派生态（不落盘）：stalled（running 且心跳超时）、stale（进程死且未 settle）
```

### 7.2 转换规则（`runs.settle()` 唯一写入口）

- **首次 settle 获胜**：`settle` 时若 `meta.settle` 已非空，直接返回旧值并 `log.warn`，不覆盖。修掉「kill 之后 2 秒才写 DONE」的竞态。
- `done` 只能由「result.json 校验通过」产生；worker 写 DONE 只把状态推到 `needs_input`（等待校验），不是 `done`。
- `invalid` 是 settle 结果，不是运行态；`status` 对外显示 `invalid`，退出码 `EXIT_INVALID=4`（复用现有 4 也行，但需文档明确）。
- `stop`：`running|needs_input → stopping →`（已实现 kill_tree）→ `settle(cancelled)`；重复 stop 幂等返回 `already_ended`。
- 进程自然退出但无 DONE/BLOCKED → `settle(failed)`；**已 settle 后进程还在跑** → 强制 kill（backstop），不再改状态。

### 7.3 对外状态映射（兼容 v1 消费者）

| v2 | `status` 显示 | 退出码 |
|---|---|---|
| starting | starting | 0 |
| running | running | 0 |
| needs_input（有 DONE 待校验） | running | 0 |
| settled/done | done | 0 |
| settled/blocked | blocked | 2 |
| settled/invalid | invalid | 4 |
| settled/failed | failed | 3 |
| settled/cancelled | killed | 3 |

`compute_status` 保持纯读：发现 `meta.settle` 就直接映射；没有就按现有逻辑推导。**不新增文件轮询成本**。

---

## 8. 命令面

### 8.1 `dispatch`（扩展）

```bash
python teamctl.py dispatch \
  --backend opencode --feature-dir <abs> --prompt <abs> \
  --run-id t02-r1-coding-a2          # 新：替代 --name，自动校验四元组
  # 兼容：--name 仍可用（legacy）
  --workdir <abs> [--worktree t02]
```

新增拒绝情形：

| 情形 | 退出码 | 信息 |
|---|---|---|
| attempt 跳号/重复 | 11 | 期望 `a3`，收到 `a5` |
| attempt > 3 | 14 | 需 `--allow-attempt-overflow` |
| 活跃 run ≥ `--max-running`（默认 4） | 12 | 列出活跃 runId |
| worktree 分支已被占用 | 11 | 建议 `--worktree t03` |

### 8.2 `gate`（新）

```bash
python teamctl.py gate --feature-dir <abs> --run <runId> \
  --name compile --expect pass -- mvn -o -q compile
```

行为：

1. 从 meta 读 `workdir`，记录 `headSha` / `dirty`（`git rev-parse HEAD`、`git status --porcelain`）
2. `subprocess.run(cmd, cwd=workdir, shell=False, capture_output=True)`（Windows 下 `mvn` → `mvn.cmd`，复用 `prepare_command`）
3. 写 `evidence/<name>.log`（>2MB 时保留头 200 行 + 尾 800 行并标注截断）
4. 写 `evidence/<name>.receipt.json`
5. 退出码：`0` gate 符合预期；`10` gate 不符合；`1` 执行错误

receipt 格式：

```json
{
  "schema": 2, "runId": "t02-r1-coding-a2", "name": "compile",
  "cmd": ["mvn", "-o", "-q", "compile"], "cwd": "F:\\...",
  "expect": "pass", "exit": 0, "ok": true,
  "startedAt": "...", "endedAt": "...", "durationMs": 61234,
  "headSha": "5179194", "dirty": false,
  "log": "evidence/compile.log", "logBytes": 8123,
  "tail": "…最后 20 行…"
}
```

### 8.3 `collect`（扩展 `--verify`）

```bash
python teamctl.py collect --feature-dir <abs> --run-id t02-r1-coding-a2 --verify
```

- 无 `--verify`：行为不变（读 DONE/BLOCKED/日志尾），**不触发 settle**。
- 有 `--verify`：执行 §6.3 校验 → `settle(done|invalid)` → 打印 `invalidReasons`。
- `--verify` 会**亲自重跑** `compile`（coding）或 `verify`（testing），与 result.json 声明比对；不一致 → invalid，并写明「声明 0，实跑 1」。这是「主 agent 亲自重跑 verify」的代码化。

### 8.4 `close`（新）

```bash
python teamctl.py close --feature-dir <abs> --ticket 02 --render-index
python teamctl.py close --feature-dir <abs> --all
```

前置条件（全满足才写 `## 关闭记录` 并改 `Status: done`）：

1. 目标 ticket 当前 `Status: test-passed`
2. 该 ticket 无 `invalid`/`failed` 的未处理 run
3. 最近的 testing run 有 `report` 且 `verify` receipt `ok`
4. `retro.md` 存在，且「改进项」表格 ≥1 行
5. `acceptance/READY.md` 存在（由 `accept --render` 或手工提供均可，P0 不校验内容）
6. 用户确认开关：`--user-confirmed <日期或说明>`（**必填**，防止自动化把 done 提前）

失败时退出码 `15`，打印逐条原因（可直接贴给用户）。

### 8.5 `index`（新，或被 `close --render-index` 调用）

```bash
python teamctl.py index --feature-dir <abs>
```

生成 `INDEX.md`：run 表格 + 每 ticket 汇总（轮次分布、invalid 次数、总时长、阻塞原因 top3）+ 未闭环项清单。

---

## 9. 已知限制（必须在文档里写出来，不要假装安全）

1. **worker 能伪造 receipt**：codex 有 `--add-dir {feature_dir}`，可写 evidence 目录。P0 的防线是「`collect --verify` 重跑 compile/verify」+「receipt 的 headSha 必须等于当前 HEAD」，而不是密码学签名。P1 若要真防伪，再加 per-feature HMAC key（key 只存在 teamctl 进程内存/用户目录）。
2. **`red` 无法重跑**（重跑要 revert 代码），只能靠 log + headSha 时间序交叉校验。
3. **attempt ≤ 3 是默认值**，可用 flag 越过；越过会记录在 meta，retro 时能看到。
4. **v1 镜像双写**有一致性风险（写到一半崩溃）。缓解：先写 v2，再写镜像；镜像失败只 warn，不阻塞。

---

## 10. 自测计划（P0 的验收标准）

新增 fake backend，不依赖 codex/opencode：

```json
"fake": {
  "enabled": true,
  "command": ["python", "{scripts}/fixtures/fake_worker.py", "--mode", "{fake_mode}", "--run", "{name}"],
  "prompt_mode": "bootstrap"
}
```

`fake_worker.py` 支持 `--mode done|blocked|stall|die|invalid|slow`，写 progress/DONE/BLOCKED 并 sleep。

必须覆盖（`selftest_teamctl.py`）：

| 用例 | 断言 |
|---|---|
| T1 正常编码 | starting→running→（DONE）→`collect --verify`→done；receipt 三件套存在 |
| T2 缺 result.json | `collect --verify` → invalid，reasons 含 `missing_result` |
| T3 gate 声明与实际不符 | 声明 compile exit 0，实跑 1 → invalid，reasons 含 `gate_mismatch` |
| T4 删测试 | result 中 `deletedTests` 非空 → invalid |
| T5 attempt 跳号 | dispatch `a3` 而只存在 `a1` → 退出 11 |
| T6 第四轮 | `a4` → 退出 14，带 flag 后成功且 meta 记录理由 |
| T7 并发上限 | 4 个 running 时第 5 个 → 退出 12 |
| T8 kill | kill 后状态 cancelled，再写 DONE 也不改状态（首次 settle） |
| T9 stall | 心跳 900s 超时 → stalled（用可注入的时钟/小超时参数） |
| T10 close 拒绝 | 缺 retro → 退出 15，列原因 |
| T11 close 成功 | 补齐后 → Status: done，`## 关闭记录` 含 receipt 引用 |
| T12 v1 兼容 | 旧目录（无 runs/）仍能 `status`/`collect` |
| T13 INDEX | 生成表格，行数 = run 数，含轮次汇总 |

T1–T13 全绿 = P0 完成。`python selftest_teamctl.py` 一条命令跑完，<90 秒（fake backend 用短 sleep）。

---

## 11. 文档改动（与代码同一 commit）

| 文件 | 改动 | 预估 |
|---|---|---|
| `SKILL.md` | 目录约定加 `runs/`、`INDEX.md`；命令表加 `gate`/`close`/`index`；「门禁分层」表加「凭据由 teamctl 产生」；run 命名规则 | +25 / -10 行 |
| `references/orchestrator.md` | 阶段 4/5 的派发改为 `--run-id`；回收改为 `collect --verify`；阶段 7 改为 `close` | +20 / -8 行 |
| `references/testing-agent.md` | 报告落点不变，但必须回传 `result.json` 的 `report` 字段 | +6 行 |
| `references/acceptance.md` | 关闭必须走 `close --user-confirmed` | +4 行 |
| 新增 `references/contract-v2.md` | 给 worker 看的 result.json 写法（≤60 行，避免主 SKILL 膨胀） | 新 |

派发词模板里加两行（否则 worker 不知道要写 result.json）：

```
收尾除了 .DONE，还要写 runs/<runId>/result.json（字段见 agent-team/references/contract-v2.md）。
门禁命令不要自己贴输出当凭据，由主 agent 用 teamctl gate 产生 receipt。
```

---

## 12. 实施顺序（每步可独立验证）

1. `tclib/runid.py` + 测试（纯函数，最安全）
2. `tclib/layout.py` + `runs/` 目录创建 + v1 镜像（dispatch 走通）
3. `tclib/gates.py` + `gate` 命令 + 测试（用 fake 命令 `python -c "exit(1)"`）
4. `tclib/contract.py` + `collect --verify` + 状态机 settle 改造
5. `tclib/close.py` + `close` + `retro`/`READY` 检查
6. `tclib/index.py` + `index`
7. fake backend + T1–T13
8. 文档改动 + `--legacy-layout` 回退验证

**风险点**：第 4 步动 `compute_status`，是现有唯一被真实使用的读路径 → 必须先补 T12（v1 兼容）再动。

---

## 13. 完成后的直接收益（可度量）

跑完第一个 feature 后应能回答：

- 每个 ticket 的真实轮次分布（现在只能靠文件名猜）
- `invalid` 占比（= 多少次「DONE 是假的」）
- 从 `test-passed` 到 `done` 的耗时（现在完全不可见，maf 那次是 ∞）
- 哪个 role 是瓶颈（编码返工 vs 测试环境）
- 每次 run 的时长/前端后端分布

这些数字就是下一版 P1（状态机细化、并发调度、日志摘要器）的输入，而不是拍脑袋。
