# 双轴独立审查（code-review）

> 来源：mattpocock/skills @4ae2317 `code-review`。用于 `verify-gate` 流程第 4 步，替换“自己再看一眼”的伪审查。

对 `HEAD` 与一个固定点之间的 diff 做两轴审查：

- **Standards**：代码是否符合仓库写明的编码标准（含坏味道基线）？
- **Spec**：代码是否忠实实现了 ticket / spec？

两轴**各自独立**，用两个新鲜上下文的子 agent（或两次独立通读）执行，最后由主 agent **原样并列**汇总。不要合并、不要重排——一轴通过不代表另一轴通过。

## 1. 固定固定点

用用户/主 agent 给的 commit、branch、tag 或 `HEAD~N`。没给就问。先验证：

```bash
git rev-parse <fixed-point>
git diff <fixed-point>...HEAD        # 三点，对 merge-base 比较
git log <fixed-point>..HEAD --oneline
```

ref 不存在或 diff 为空，就在这里失败，别带进两个子 agent。

## 2. 找 Spec 来源

按顺序：commit message 里的 `#123` → 主 agent 给的路径 → `.scratch/<feature>/spec.md` 或 `issues/*.md` → 问用户。确实没有 spec 时，Spec 轴跳过并注明“无 spec 可对”。

## 3. 找 Standards 来源

仓库里所有写“代码该怎么写”的文件：`CODING_STANDARDS.md`、`CONTRIBUTING.md`、`AGENTS.md`、lint 配置说明等。工具已强制的规则跳过，不重复报。

## 4. 坏味道基线（仓库标准优先）

每条都是**判断项**，不是硬违规，写成“possible X”：

| 坏味道 | 表现 → 处理 |
|---|---|
| Mysterious Name | 名字看不出做什么/存什么 → 重命名；起不出诚实名字说明设计含糊 |
| Duplicated Code | 同一逻辑形状在多个 hunk/文件重复 → 抽共享形状 |
| Feature Envy | 方法过度访问别的对象数据 → 把方法移到数据那边 |
| Data Clumps | 同几个字段/参数总一起出现 → 收成一个类型 |
| Primitive Obsession | 用原始类型/字符串代替领域概念 → 给概念一个小类型 |
| Repeated Switches | 同一类型的 switch/if 级联反复出现 → 多态或共享映射 |
| Shotgun Surgery | 一个逻辑改动要散改很多文件 → 把一起变的收进一个模块 |
| Divergent Change | 一个文件因多个不相关原因被改 → 按原因拆分 |
| Speculative Generality | 为 spec 没有的需求加抽象/参数/钩子 → 删掉，等真需要 |
| Message Chains | 长 `a.b().c().d()` 导航 → 在第一个对象上藏起整条链 |
| Middle Man | 类/函数主要只是转发 → 删掉，直接调目标 |
| Refused Bequest | 子类忽略/重写大部分继承 → 改用组合 |

## 5. 两轴 brief

**Standards**：给 diff 命令、commit 列表、标准文件清单、上面的坏味道基线全文。要求：
> 按文件/hunk 报告：(a) 违反仓库标准的地方，引用“文件 + 规则”；(b) 发现的基线坏味道，点名并引用 hunk。区分硬违规与判断项：仓库标准可以是硬违规，坏味道永远是判断项，仓库标准优先。跳过工具已强制的项。400 字以内。

**Spec**：给 diff 命令、commit 列表、spec 内容/路径。要求：
> 报告：(a) spec 要求但缺失/只做了一半的；(b) diff 里没被要求的行为（scope creep）；(c) 看似实现但实现不对的。每条引用 spec 原文。400 字以内。

## 6. 汇总

分 `## Standards` / `## Spec` 两节并列输出；不改写、不交叉排序。末尾各给一句：本轴问题数 + 本轴最严重问题。**不要跨轴选一个总冠军**。

## 轻量模式（小 diff）

单文件、<50 行改动时，可由主 agent 顺序做两遍（先只看标准，再只看 spec），但仍要分开记录、不互相污染。超过 50 行或跨模块，用两个子 agent。
