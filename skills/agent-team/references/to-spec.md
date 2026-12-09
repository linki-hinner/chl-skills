# to-spec（内置文档链第 2 步）

> 来源：mattpocock/skills @4ae2317，按 agent-team 本地 `.scratch` 模式改写。
> **前置：** 原型已 `confirmed`（或阶段 0 已在对话里说明跳过原型）。先用对话确认的结论提炼假设；若用户要求留档，再读 `.scratch/<feature>/prototype.md`。不要重新采访用户。

把当前对话与代码理解**综合**成 spec。**不要再采访用户**；只整理已经谈定的内容。默认落 `.scratch/<feature>/spec.md`；项目配置了真实 tracker 时按 `project-profile.md` 发布。

## 流程

1. **探索代码库**（若还没做）：用项目术语表的词汇，遵守相关 ADR。
2. **先定测试 seam**：画出准备在哪些 seam 验证本 feature。优先复用已有 seam，用**最高**的 seam；新 seam 越少越好，理想是一个。每个 seam 写一句“能抓住什么 / 漏掉什么”。
3. **与用户确认 seam 清单**——这是编码与测试 agent 的契约，没确认不写 spec。
4. 按模板写 spec，用户确认后落盘。

## spec 模板

```markdown
## Problem Statement

从用户视角描述问题。

## Solution

从用户视角描述解决方案。

## User Stories

1. 作为 <角色>，我想要 <能力>，以便 <收益>
2. …（尽量完整，覆盖各方面）

## Implementation Decisions

- 要建/改的模块
- 模块接口的变化
- 技术澄清、架构决策
- Schema / API 契约 / 关键交互

不要写具体文件路径或代码片段（很快过时）。例外：原型产出的、
能比散文更精确表达决策的片段（状态机、reducer、schema、类型形状），
可内联并注明来自原型。

## Testing Decisions

- 什么算好测试：只测外部行为，不测实现细节。
- 在哪些 seam 测；每个 seam 抓什么、漏什么。
- **编码 agent 先写的那一条失败测试**：哪个 seam、复现什么行为/问题、
  预期红色输出是什么。
- 同类测试的既有先例（prior art）。

## Out of Scope

明确不做什么。

## Further Notes

其他补充。
```

## agent-team 约定

- `Testing Decisions` 是编码/测试的契约：交付级 = 集成测试（真实中间件，绑 `verify`），迭代级 = 纯逻辑单测；mock 只允许纯算法与不可真调的外部付费引擎。
- 红测试只要求**一条**，覆盖本 ticket 的核心行为/回归；边界矩阵交测试 agent。
- 不写具体文件路径和代码片段；不把实现清单写成 spec。
- 用户确认后，spec 是需求唯一出口；后续变更改 spec，不口头传递。
