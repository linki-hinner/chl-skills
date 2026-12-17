# App 实机验证：从“会用模拟器”到“交出可信证据”

本文件是 `scripts/mumu.py` 的方法论补充。目标是让 agent 在 MuMu 里替用户走完真实用户路径，并产出**能复核的截图/录屏/日志证据**，而不是只跑通命令。

> 多 agent 共用本机 MuMu 时，`mumu.py` 的所有命令都要带公共参数 `-v <实例号> --owner <唯一标识>`（或环境变量 `MUMU_INSTANCE` / `MUMU_AGENT`）；单步命令必须先 `lease acquire -v <N> --owner <id> --purpose "..."` 拿到该车道会话租约，结束时 `lease release`；`run` / `record` 自动占道（自己已持会话租约则沿用不释放），被其他占用者占着且没加 `--wait <秒>` 会直接失败（退出码 3）。先 `lease status` 看现场，规则与容量见 `SKILL.md`〈多 agent 车道与排队租约（强制）〉。下文命令均省略公共参数。

## 1. 验证循环

```text
读项目 profile → 自检 → 感知（前台/控件树/截图）→ 操作 → 等待+断言 → 截图/录屏 → 核对证据 → 汇报
```

- **先占道**：`lease status` 选一条空闲车道（实例 0/1）→ 单步探索先 `lease acquire -v <N> --owner <id> --purpose "<用途>" --wait <秒>`；直接 `run` 可让它自动占道。证据里的 `result.md` 会记录实例号与占用者（`设备：...（MuMu 实例 N；占用者 ...）`），录制期间该实例只属于你，这正是录屏可信的前提：租约在手才不会有别的 agent 的 tap/切页混进视频。结束 `lease release`。
- **项目 profile**：包名、启动 Activity、首页锚点文案、登录态要求、测试账号、不可点的危险按钮。写在项目文档里，skill 不写死任何 App。
- **先用文本树，后看图**：`ui` 输出 `文本 | 中心坐标 | bounds | clickable/focused | 类型`，比让模型读整张 1080×1920 截图便宜且精确；只有没文本的界面或要确认视觉结果（弹窗、错误提示、图片）才 `shot` 后看图。
- **先定位再操作**：`tap-text` 按文本/content-desc 找到节点中心再点，不手写坐标；多匹配时先 `--dry-run` 或 `ui --find` 看清所有候选，再 `--index`。
- **每步都有断言**：点了以后用 `wait-text` 等目标页文案出现；输入后用 `ui --find` 确认文字进了输入框；页面变化后 `wait-stable` 再截图。不要“点了就当成功”。
- **要看见失败**：`run` 任一步失败会截 `99_failure.png` 并生成 FAIL 的 `result.md`；汇报时贴失败步骤、截图、相关 logcat，不猜原因。

## 2. 等待策略

| 场景 | 用什么 | 备注 |
|---|---|---|
| 等某个文案/按钮出现 | `wait-text "文案" --timeout N` | 默认 15s；冷启动 debug 大包给 30~35s |
| 等页面切换/动画结束 | `wait-stable --settle 1.5` | 连续截图 MD5 相同达到 settle 秒才算稳定 |
| 等固定时间（如 toast/网络） | `sleep` 步骤或 `Start-Sleep` | 尽量少用，优先 wait-text |
| 步骤后立即截图 | `wait-stable` 后 `shot` | 避免截到过渡帧 |

- `uiautomator dump` 在白屏/转场/通话等场景可能报 `ERROR: null root node`：脚本会自动重试，仍失败就等 `wait-stable` 后再试或改用截图。
- 模拟器刚启动：`ensure` 轮询 `is_android_started`（冷启动可到 220s，热启动约 20s；内存紧张时第二实例可能更慢/需要重试）。`ensure` 前必须已持该车道会话租约；长等待期间租约由命令内后台心跳续期。
- App 被 `force-stop` 后首次启动：白屏可能持续十几秒，`wait-text` 超时给 35s。

## 3. 定位与输入要点

- **坐标基准**：`shot`/`screencap` 的实际像素尺寸，不是 `wm size` 的 Physical size；旋转后尺寸会变，`doctor` / `shot` 输出里有宽高。
- **匹配规则**：`tap-text` 默认在 `text` 和 `content-desc` 里做子串匹配，`--exact` 精确匹配；命中多个时按控件树顺序取第一个，`--index` 选第 N 个。Flutter/自绘控件常常把按钮文案放在 `content-desc`（如 `Button`），也能匹配。
- **匹配可能命中非预期控件**：卡片容器和内部按钮的文案可能都包含同一个词，点击容器和点按钮的行为不同。关键操作前用 `ui --find` / `--dry-run` 看 `bounds` 和 `clickable`。
- **输入**：`type "你好 world 123"` 支持中文和空格（空格用 KEYCODE_SPACE 逐段输入）。输入前先点输入框确认 `focused`；输入后用 `ui --find` 再验证一次。要清空输入框：点输入框后发 `key` 的 `delete` 若干次，或 `input keyevent 123` 移到末尾再删。
- **返回**：`key back` 有时会退出 App 或关抽屉/弹窗，不等于“回上一页”；每步后仍要 `foreground` / `wait-text` 校验实际落在哪里。
- **启动**：`launch pkg` 走 `monkey -p pkg -c LAUNCHER 1`；debug 包可能有额外 LAUNCHER 入口（如 LeakCanary），会随机进调试页。用 `launch pkg --activity .ui.MainActivity` 显式启动（`run` 场景支持顶层 `activity`）。`run` 的 `launch` 用 `am start -a MAIN -c LAUNCHER -n pkg/activity`。
- **语音/相机/WebView**：语音按键无法用 adb 真说；优先走同页面的文字输入框。WebView 页面控件树可能不完整，必要时先截图看布局再按坐标操作。

## 4. 场景编写建议（`run`）

1. 场景名/包名/Activity 放顶层；`record: true`；日志过滤按项目改。
2. 首步 `launch` → `wait-text` 首页锚点（timeout 30~35）→ `wait-stable` → `shot`。
3. 每个关键页面：`tap-text` → `wait-text` 断言新页面文案 → `wait-stable` → `shot`。
4. 有输入/选择/开关：操作后加 `shot` 或 `ui --find` 验证状态真的变了。
5. 返回路径也验证：`key back` → `wait-text` → `shot`，确保回到预期页面。
6. 结尾让 App 停在安全/初始页面；若场景动了数据或登录态，要设计恢复步骤。
7. 场景是 JSON（UTF-8），文件放项目目录的证据/测试流程下，例如 `<project>\test-scenarios\smoke.json`。

### 证据包自查

汇报前逐条确认：

- [ ] `result.md` 中结果 PASS、步数齐全、没有跳过
- [ ] `video.mp4` 能被 ffprobe 解出、时长覆盖整段流程、帧数 ≈ 时长×15（`-count_frames`）
- [ ] 从录屏中间抽 1~2 帧确认拍到的是目标 App 当前页面（不是黑屏/冻结旧画面/别的 App）
- [ ] 关键截图（`NN_*.png`）内容正确，不是白屏/旧图
- [ ] 没有多余的临时文件留在设备或宿主目录

抽帧核对示例：

```powershell
ffprobe -v error -select_streams v:0 -count_frames -show_entries "stream=width,height,nb_read_frames:format=duration" -of default=nw=1 evidence\video.mp4
ffmpeg  -hide_banner -loglevel error -y -ss 8 -i evidence\video.mp4 -frames:v 1 evidence\check_8s.png
```

## 5. 录屏机制与排错

`record` / `run` 的 `window` 方式（默认，**只录制 MuMu 窗口，不抢焦点**）：

- 机制：对 MuMu 的渲染窗口句柄调用 Win32 `PrintWindow(hwnd, hdc, PW_RENDERFULLCONTENT=2)`，`GetDIBits` 取 BGRA 帧，按 fps 通过管道喂给 ffmpeg rawvideo 编 H.264 MP4；偶数化用 `scale=trunc(iw/2)*2:trunc(ih/2)*2`（如 747×1328 → 746×1328）。
- **用户可以在别的窗口继续干活**：MuMu 被其它窗口遮挡、不在前台、甚至移出屏幕都不影响；录到的只有 MuMu 窗口内容，不会把覆盖在它上面的窗口录进去，也不会置顶/抢焦点。
- **最小化也能录，且不会在主屏弹窗**：`IsIconic` 时先记下 `GetWindowPlacement` 的原始窗口矩形，然后 `ShowWindow(SW_SHOWNOACTIVATE=4)` 恢复（不激活、不抢焦点）并**立即移到副屏**（`EnumDisplayMonitors` 动态取当前非主屏工作区，按原窗口大小居中）。脚本使用 Per-Monitor-V2 DPI 感知，跨不同 DPI 的副屏后等待窗口/渲染区尺寸稳定（约 0.8s，Qt 会自适应缩放），再按最终渲染区尺寸抓帧。录制结束先 `SW_HIDE` 隐藏，再把隐藏窗口移回原主屏位置并等尺寸稳定/必要时纠正，最后 `SW_MINIMIZE` 还原最小化——主屏全程无可见弹窗，前台窗口不变。实测（当前布局：主屏 2560×1440@144dpi，副屏 1920×1080@96dpi）：最小化下 `record --duration 3` → `placed_on_secondary=true`、30fps、98 帧、`failed_frames=0`、视频 492×876、内容铺满 99%、结束后 `IsIconic=true` 且窗口原位、前台窗口未变。原窗口高度若超过主屏工作区，被 Windows 贴合后可能略矮（1394→1381）。
- 只有一个显示器（无副屏）时：仍 `SW_SHOWNOACTIVATE` 在原位置无激活恢复，但窗口可能出现在你前台窗口没盖住的地方；单屏分支未单独实测。
- 默认 **30fps**（`--fps` 可调；`run` 场景顶层 `fps` 字段可覆盖）。实测 747×1328 下 `PrintWindow+GetDIBits` 约 12.1ms/帧（≈82fps），整条抓帧→管道→ffmpeg 编码流水 244 帧/4.03s（≈60fps），30fps 可稳定满足；偶发采集慢于节拍时重复当前帧补齐时间，视频时长≈真实时长，抓取失败帧复用上一帧并计入 `failed_frames`。
- 限制：`hide_window` 隐藏状态下抓不到（先 `show_window`）；录制中**不要改 MuMu 窗口大小/旋转屏幕/手动最小化**，会在该段冻结或分辨率不匹配；锁屏/睡眠同样会中断；不含系统内部音频。副屏 DPI/缩放与主屏不同时，MuMu 移到副屏后窗口会自适应缩小，录制分辨率随之变化（如 1920×1080@96dpi 副屏上约 492×876，内容完整；关键步骤截图仍是设备侧 1080×1920）。
- 为什么不用 ffmpeg `gdigrab -i desktop`：抓的是屏幕合成结果，MuMu 被遮挡时录到的是盖在它上面的窗口；必须置顶并抢前台才能用。为什么不用 `-i hwnd=...`：只抓到窗口外框/标题栏，GPU 渲染区域全黑。为什么不用 adb `screenrecord`：本机 MuMu Android 15 引擎实测任意时长只输出 1 帧。`--method adb` 仅在其他环境备用（>170s 会分段并用 ffmpeg concat）。
- 车道租约：`record` / `run` 启动时自动占用目标实例车道（空闲则占、结束含失败自动释放；自己已持会话租约则沿用且不释放），被其他占用者占着直接失败退出码 3，带 `--wait <秒>` 才 FIFO 排队；录制全程独占该实例，别的 agent 无法在同一实例上操作。**后台 `record` + 手动步骤**：先 `lease acquire -v <N> --owner <id>` 拿会话租约，再后台起 `record`（沿用会话租约），再逐条执行都带同一 owner 的单步命令，最后 `lease release`；不要在无会话租约时只靠 `record` 的自动临时租约（它结束就会释放）。租约/占道错误不要靠换 owner 绕过，先 `lease status` 看 holder/用途/剩余租约/队列。
- 排查：如果视频黑屏/冻结——检查录制期间是否最小化/隐藏/缩放过窗口或被锁屏，或是否绕过了租约让别的 agent 在同一实例上操作/改窗口；如果是别的 App/桌面画面，说明用的不是当前 `window` 方式（旧版 gdigrab），更新脚本重录。`failed_frames` 相对总帧数很小属正常（转场瞬间抓取失败）。
- `record --duration N` 是阻塞命令，启动/收尾约 1~3s；录制时长要覆盖操作。`run` 在单进程内同步录完整场景，时长刚好覆盖步骤，推荐验收用。

## 6. 证据与汇报模板

证据目录约定（`cwd/evidence/<timestamp>-<name>/` 或 `run --out` 指定，建议放项目目录）：

```text
evidence/20261216-104500-smoke/
├── video.mp4
├── 04_home.png
├── 07_settings.png
├── 10_back_home.png
├── logcat.txt
└── result.md
```

汇报时给用户：

- 结论：通过 / 失败，对应哪条需求
- 证据目录路径、`result.md`、`video.mp4` 与关键截图文件名
- 操作路径（步骤清单）和每步断言依据
- 若失败：失败步骤、`99_failure.png`、`logcat.txt` 里的关键报错、是否环境问题

## 7. 实机验证安全红线

- 先占道再操作、结束释放：不绕过租约直连 adb/MuMuManager 动别人的实例，不对活跃占用者 `--force` 释放，不往别人车道装包/改配置。
- 不擅自卸载/重装/清数据/退出登录；必须做时先备份并征得同意。
- 不点真实副作用按钮（发送/拨号/支付/删除/提交）；需要用测试账号或先确认。
- 任务结束把 App 留在初始/安全页面。
- 清理 `/sdcard` 临时 dump/截图/录屏；本地证据目录保留给用户，但不要上传/外传含个人数据的截图或录屏。
