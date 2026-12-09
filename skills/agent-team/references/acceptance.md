# 用户验收包（acceptance）

> **原型阶段不产出验收包。** 原型只用代码 + 2–3 条测试 + 一次演示让用户确认方向；`prototype.md` 仅在用户要求留档时存在；`READY/MANUAL/ACCEPTANCE` 只在交付模式、ticket 到 `test-passed` 后创建。

你是主 agent，所有 ticket 已到 `test-passed`（待用户验收）。先加载 `user-acceptance` skill 执行验收包——12 条硬规则、`READY/MANUAL/scripts` 目录约定、交接前自检都在那里；本文件只写 agent-team 的交付与关闭要求。

## agent-team 额外要求

1. **不提前 done。** 验收开始前确认所有 ticket 状态为 `test-passed`；用户确认前不得改 `done`。
2. **环境先就绪。** 按 `user-acceptance` 规则 2/7/9 拉起中间件、backend、frontend、worker/消费者，并做端口/HTTP/浏览器自检；不要让用户先解决启动问题。
3. **落点。** 验收包放 `.scratch/<feature>/acceptance/`；`ACCEPTANCE-<日期>.md` 只做索引与结论，不复制大段日志。
4. **关闭写回。** 用户确认后，逐个 ticket 写 `## 关闭记录`（验收时间、依据、结果、遗留、证据路径），再改 `done`。
5. **提交时序。** 用户确认交付后提交，commit 带 `[verified]`；用户未确认前不宣称完成、不改 `done`。
6. **清理状态。** 验收库、槽位、临时账号、token、`.state.json` 的清理状态写入验收报告；共享资源余量与释放方式写清楚。
7. **证据归位。** 正式脚本放 `acceptance/scripts/{quick,detailed}/`；日志/截图放 `test-runs/<日期>/evidence/`；一次性工具放 `test-runs/<日期>/scripts/`，每类配 `README.md` 说明保留理由。
8. **关闭后复盘。** 用户确认交付后，按 `references/retro.md` 做 15 分钟复盘，只落 1–3 条环境改进；通用教训写回 `agent-team` 的 reference。
