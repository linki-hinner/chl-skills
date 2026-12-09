# retro（交付后复盘）

> 来源：mattpocock/skills @4ae2317 `retro`，按 agent-team 改写。
> 目标：改**agent 的工作环境**，不改业务代码。15 分钟内出一份可执行的改进清单。

## 何时做

- 每个 feature 关闭后（用户验收通过）。
- 某轮交付特别不顺时（中断、返工、误判、漏测），可单独触发。
- 原型结束（confirmed/rejected）只做 5 分钟轻复盘，结论在对话里给出；用户要求留档时才写 `prototype.md`，不产出 `retro.md`。
- 默认在当前会话做；会话已清空则看该 feature 的 `prompts/`、`rounds/`、`test-runs/`。

## 找什么（按严重度排）

1. **导航**：agent 找文件/找入口花了很久？加一条 `AGENTS.md` 指针或目录 README。
2. **自动检查**：这次犯的错能不能被 lint / 类型 / 测试 / 脚本提前拦住？先看仓库已有的 check 命令是否根本没接上；能做成确定性检查的，不要只写规则。
3. **coding standard**：只有**判断类**问题（跨文件一致性、风格取舍）才写进 `CODING_STANDARDS.md`；机械问题一律做检查。
4. **steering 文件**：`AGENTS.md` / `CLAUDE.md` 是否太长、有失效指令（no-op）？把能自动化或能移走的移走。
5. **工具经济**：有没有昂贵又低效的调用（全量日志、反复扫全库）？能否加一个脚本/MCP 工具。
6. **信息获取**：关键信息当时拿不到（日志没开、第三方只读权限缺失）？补上访问方式。
7. **流程**：这次的中断/返工是否暴露了微流程缺口（缺 DONE、缺进度、缺边界）？改 `agent-team` 的规则或 `teamctl`。

## 产出

落 `.scratch/<feature>/retro.md`（feature 已关则放 `docs/agents/retro-<YYYY-MM-DD>.md`）：

```markdown
# Retro: <feature> / <日期>

## 事实
- 轮次：编码 N 轮 / 测试 N 轮；中断 N 次；阻塞 Bug N 条
- 主要耗时：<环节>

## 改进项（按严重度）
| # | 类型 | 问题 | 动作（文件/命令） | 验收方式 |
|---|---|---|---|---|

## 已落地
- [ ] <动作> → <文件/commit>
```

## 规则

- **一次只落 1–3 条**，做完再开下一批；不要写一份没人执行的清单。
- 机械问题做成检查，判断问题才写成标准。
- 改的是 skill / 项目规则 / 脚本 / 环境，不改业务代码；业务 bug 走正常 ticket。
- 复盘中发现的跨 feature 通用教训，写回 `agent-team` 对应 reference，而不是只留在本次 `retro.md`。
