---
name: workbench-nav
description: 工作台开工前置步骤（强制）：任务只要在本机（F:\agent-workbench）进行，第一步先读 F:\agent-workbench\Workbench\workbench.md，再动手。适用于任何项目的新任务、续接会话或压缩上下文后、排查网络/代理（127.0.0.1:7890）/Docker/端口/编码乱码/构建/模拟器问题、决定文件放哪或能否删除移动。不先读地图就探测或开工，会重复踩已知的环境坑与红线。
---

# workbench-nav

**这不是参考资料，是开工前置步骤。** 先读 `F:\agent-workbench\Workbench\workbench.md`（唯一入口），按其中的约定执行。

## 何时必须读

- 在本机开始任何新任务（不区分项目：lingxi / miaoyi / nl2sql / chl-skills 等）
- 从检查点、压缩上下文或另一个 agent 续接时
- 遇到环境异常：网络/代理、Docker、端口占用、编码乱码、构建失败、模拟器/adb
- 准备联网下载依赖或访问境外站点
- 准备新建、移动、删除文件，或不确定脚本/文档该放哪
- 用户说「之前不是有记录吗」「workbench 里写过」

## 必须带走的信息

- 红线：能不能删/移、能不能发邮件、能改哪些 skill
- 网络代理：`127.0.0.1:7890`（系统代理开关不保证开；本机服务走 `NO_PROXY`）
- 本机环境：JDK/Maven、Docker 中间件与凭据、编码坑（见 workbench.md「本机环境」节）
- 项目入口：对应项目的文档与 `AGENTS.md`

## 硬规则

1. **先查文档，再探测。** 不要用 ping / curl / 反复试错代替读地图。
2. 排障顺序：`workbench.md` → 项目文档 → 实测验证 → 才考虑绕行方案。
3. 被墙域名先走 `-x http://127.0.0.1:7890`，不要先找镜像站。
4. 任务结束把新坑回写：`workbench.md` 索引 + 对应项目文档。
