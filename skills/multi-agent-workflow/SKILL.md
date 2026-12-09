---
name: multi-agent-workflow
description: 兼容入口：多 agent 工作流已迁移到 agent-team，本 skill 只做指向。
---

# multi-agent-workflow（已迁移，仅兼容）

多 agent 工作流的完整流程、文档链、目录约定、派发纪律、issue 追踪、结果回收与用户验收，全部以 `agent-team` skill 为准。本文件不再维护流程细节，避免与主线分叉。

## 按角色加载

| 角色 | 加载 |
|---|---|
| 主 agent | `agent-team`（总入口）→ 按阶段读 `references/orchestrator.md`、`references/acceptance.md` |
| 编码 agent | 内置文档链 + `verify-gate`（先写 1 条红测试，再实现到编译通过） |
| 测试 agent | `adversarial-testing`（方法论）+ `agent-team/references/testing-agent.md`（角色补充）+ `verify-gate` |

若你是被派发的子 agent，派发词里的验收清单、产物契约与技能名优先；它们应指向 `agent-team` 的目录约定。
