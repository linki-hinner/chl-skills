# to-tickets（内置文档链第 3 步）

> 来源：mattpocock/skills @4ae2317，按 agent-team 本地 `.scratch` 模式改写。
> **前置：** 只在交付模式拆票。原型阶段不建 `issues/`、不拆 ticket；原型确认后由 spec 升级而来。

把 spec / 计划拆成 **tracer-bullet tickets**：每个 ticket 是一条窄而完整的纵向切片，并声明**阻塞边**（blocked by）。落 `.scratch/<feature>/issues/`，一个 ticket 一个文件，编号即依赖序。

## 流程

1. **取上下文**：用当前对话里的 spec；若传了路径/编号，先读全文与评论。
2. **探索代码库**（可选）：用项目术语表的词汇；找可以“先让改动变容易”的 prefactor，排在前面。
3. **切纵向切片**：

   - 每个切片穿过 schema/API/UI/测试**每一层**，是纵向而不是某一层的横切。
   - 完成后能独立演示或验证。
   - 一个切片能装进一个新鲜上下文窗口。
   - prefactor 先做。

   每个 ticket 写清阻塞边：无阻塞即可开工。

   **宽重构是例外**：一次机械改动（改列名、改共享类型）波及全库，无法单片保持绿。按 **expand–contract** 排：先加新形态（旧的不动）→ 按爆炸半径分批迁移（每批一个 ticket，阻塞于 expand）→ 最后删除旧形态（阻塞于所有迁移批）。批与批之间必须保持绿；保不住时共用集成分支，由最终 integrate-and-verify ticket 负责绿。

4. **和用户过一遍**：逐条列 Title / Blocked by / What it delivers，问粒度、阻塞边是否正确、要不要合并或再拆；用户确认后才发布。
5. **发布**：本地模式写 `issues/<NN>-<slug>.md`，从 `01` 按依赖序编号；`Blocked by` 写编号或标题，无阻塞写 `None (can start immediately)`。真实 tracker 模式见 `project-profile.md`。

## 本地 ticket 模板

```markdown
# <NN>: <Ticket title>

**What to build:** 这个 ticket 让什么端到端行为可用（用户视角，不写逐层实现清单）。

**Blocked by:** <编号/标题，或 None (can start immediately)>

**Status:** ready-for-agent

- [ ] 验收标准 1
- [ ] 验收标准 2
```

- 不写具体文件路径和代码片段（会过时）。例外同 spec：原型产出且能精确表达决策的片段可内联。
- 不关闭、不改写父 issue。
- 拆完后立刻用命令核对 frontier（`$TEAMCTL` 见 SKILL.md）：

```bash
python "$TEAMCTL" frontier --feature-dir .scratch/<feature>
```

## agent-team 约定

- 状态词表唯一：`ready-for-agent` → `in-progress` → `test-passed` → `done`。
- 一个 ticket 一个阶段一次派发；共享文件/接口的 ticket 串行，独立的才并行（见 SKILL「并发与 worktree」）。
- 修复超出原 ticket 范围（改 spec、跨 ticket、改公共接口）时，按本模板开新 ticket。
