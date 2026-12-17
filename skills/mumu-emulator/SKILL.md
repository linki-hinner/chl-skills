---
name: mumu-emulator
description: 用命令行驱动 Windows 上的网易 MuMu 模拟器做开发、自动化与实机验收：自带 scripts/mumu.py 一键完成多 agent 车道租约与排队（lease status/acquire/renew/release，一实例一车道，单步命令需持租约、run/record 自动占道，被占时退出码 3）、自检、连 adb、截图、读控件树、按文字点按、输入、等待、拉日志，或用 JSON 场景跑完整流程并产出录屏/截图/日志/result.md 证据包（录屏用 PrintWindow 只抓 MuMu 窗口：被其它窗口遮挡/后台最小化也能录，不置顶不抢焦点）；同时覆盖 MuMuManager 多开实例管理、装包、配置、root、hosts、桥接、抓包、脚本编辑器。当用户提到 MuMu、模拟器、多 agent 共用/抢模拟器、实例被占用、排队用模拟器、给模拟器装包/截图/录屏、实机测试、验收、复现 bug、验证 App 改动并要录屏证据、自动化点按时使用。
---

# mumu-emulator

**默认走工具层 `scripts/mumu.py`**（只依赖 Python 3 标准库；封装 MuMuManager + adb + ffmpeg，输出 JSON）。只有它没覆盖的高级操作（多开克隆、改配置、root、hosts、桥接、Magisk 等）才直接用 MuMuManager / adb，细节查 `references/`。

**多 agent 共用本机 MuMu 时先占车道（强制）**：本机模拟器是独占资源，默认只有 2 条车道（MuMu 实例 0、1）。所有 `mumu.py` 命令都必须显式带 `-v <实例号>`（或环境变量 `MUMU_INSTANCE`，**不再默认落到实例 0**）和占用者标识 `--owner <唯一标识>`（或 `MUMU_AGENT` / opencode 的 `OPENCODE_SESSION_ID`）。单步命令（doctor/shot/ui/tap/type/launch/logs 等）必须先 `lease acquire` 拿到该车道租约；`run` / `record` 自动占道（空闲则占、结束时释放，已被别的占用者占着时直接失败，退出码 3，加 `--wait <秒>` 才排队）。**操作前先看 `lease status`，结束时 `lease release`**。详见〈多 agent 车道与排队租约（强制）〉。

两条底层通道：

- **`MuMuManager.exe`**（安装目录 `nx_main\`）——实例级：启停/克隆/配置/装应用/取信息，返回 JSON。多开批量操作只走它。
- **`adb`**——实例内部：shell、截图、控件树、输入、装包。**整个会话固定用一个 adb 二进制**：优先级 `--adb` / `MUMU_ADB` → `ANDROID_HOME` / `ANDROID_SDK_ROOT` 的 `platform-tools\adb.exe` → PATH 上的 `adb` → MuMu 自带 adb。不同版本 adb 交替用会互杀 server 导致 `device not found`。

## 何时使用

- 用户要求**实机验证 / 验收 App 改动**、复现 bug、走一段真实用户路径，并交付**截图/录屏证据**
- 在模拟器里自动化点按、输入、等待、截图、录屏、拉 logcat
- 给模拟器装包、启停实例、连 adb、多开、改配置、改 hosts/抓包/root

App 专属信息（包名、启动 Activity、首页锚点文案、登录限制、哪些按钮危险、测试账号）**不写在本 skill**，由项目文档维护（示例：灵犀见 `Workbench\projects\lingxi\lingxi-模拟器实机验收.md`）。

## 快速开始（本机实测）

下面 `<skill>` 指本 SKILL.md 所在目录（在技能安装目录里就是该技能文件夹）。

```powershell
$py = '<skill>\scripts\mumu.py'
$owner = 'codex-smoke-fix'              # 任意唯一标识；同一会话每条命令保持一致（或设 $env:MUMU_AGENT）
python $py lease status                                  # 只看不占：两条车道谁在占、用途、剩余租约、排队名单
python $py lease acquire -v 1 --owner $owner --purpose "12580 验收-smoke" --wait 300   # 阻塞排队，最多等 300s
python $py -v 1 --owner $owner doctor                    # 自检：安装目录、adb、ffmpeg、实例、前台、屏幕尺寸
python $py -v 1 --owner $owner ensure                    # 没启动就拉起实例，等开机，disconnect/connect 重连 adb
python $py -v 1 --owner $owner shot  C:\tmp\home.png     # 设备侧截图（exec-out PNG，真实像素尺寸）
python $py -v 1 --owner $owner ui --find "登录"           # 控件树精简单行：文本 | 中心坐标 | bounds | flags | 类型
python $py -v 1 --owner $owner tap-text "调试工具"        # 按文本/content-desc 找控件并点中心（--dry-run 只看不点）
python $py -v 1 --owner $owner type "你好 world 123"      # 往聚焦输入框打字（中文、空格都支持）
python $py -v 1 --owner $owner wait-text "系统能力" --timeout 10
python $py -v 1 --owner $owner wait-stable --timeout 15 --settle 1.5
python $py -v 1 --owner $owner key back                   # back/home/enter/delete/tab/... 或数字 keycode
python $py -v 1 --owner $owner swipe 700 1100 250 1100 --ms 300
python $py -v 1 --owner $owner launch com.xxx --activity .ui.MainActivity   # 多 LAUNCHER 的 debug 包必须显式 --activity
python $py -v 1 --owner $owner foreground
python $py -v 1 --owner $owner record C:\tmp\demo.mp4 --duration 10   # 自动占用/沿用租约；只抓 MuMu 窗口（PrintWindow，被遮挡也能录，不抢焦点）
python $py -v 1 --owner $owner logs C:\tmp\logcat.txt --lines 2000 --filter "flutter|lingxi"
python $py -v 1 --owner $owner run scenario.json --out C:\proj\evidence\20261216-smoke   # 自动占道，一次出全套证据
python $py lease release -v 1 --owner $owner             # 结束释放；忘了释放会按 TTL（默认 900s）自动过期
```

- 上面为了直观在每条命令都写了 `-v 1 --owner $owner`；也可以设 `$env:MUMU_INSTANCE='1'`、`$env:MUMU_AGENT='codex-smoke-fix'` 代替命令行里的 `-v` / `--owner`（opencode 会自动用 `OPENCODE_SESSION_ID` 作 owner，但同一 opencode 会话里并行开的多个 subagent 继承同一个 ID，必须各自显式传不同的 `--owner`）。
- 没有 `-v`（也没设 `MUMU_INSTANCE`）会直接报错，不会落到实例 0；除 `run`/`record`（没给 owner 时自动用 `auto-<pid>` 作临时 owner）外，其余命令和 `lease acquire/renew/release` 没给 `--owner`（也无环境变量）会报错提示。
- `python` 在 PowerShell 里默认控制台编码可能乱码，脚本已把 stdout 设为 UTF-8；若仍乱码先 `[Console]::OutputEncoding=[Text.Encoding]::UTF8`。

## 多 agent 车道与排队租约（强制）

本机多个 agent（opencode / codex / claude 等）共用同一台 MuMu 时，**一个实例同一时间只能被一个占用者使用**。租约状态放在本机共享目录，所有 agent 通过同一份 `state.json` 看到现场，不需要常驻服务或数据库。

### 规则

1. **一实例一车道**：默认车道 `[0, 1]`，配置文件 `F:\agent-workbench\Workbench\mumu-lanes\config.json`（`{"lanes":[0,1],"default_ttl":900}`；可用环境变量 `MUMU_LANE_DIR` 换目录、`MUMU_LANES=0,1` 覆盖车道）。`mumu.py` 拒绝不在 lanes 里的 `-v` 实例号。
2. **单步命令必须先持租约**：`doctor/ensure/foreground/shot/ui/tap-text/tap/swipe/type/key/launch/wait-text/wait-stable/logs` 在目标车道未被自己（且是会话租约）占住时直接失败，退出码 `3`；报错 JSON 里带 `lane`（当前 holder/用途/已用/剩余/队列）和 `lane_dir`。
3. **`run` / `record` 自动占道**：进程启动时自动获取该车道临时租约（默认 TTL 120s，后台心跳续期），结束（含失败/异常）在 `finally` 里释放；若目标车道已被**其他占用者**占着或排队中轮不到，直接失败退出码 `3`，带 `--wait <秒>` 才按 FIFO 排队。若调用者自己已持有该车道的**会话租约**（`lease acquire` 拿的），`run`/`record` 沿用该租约且结束时**不释放**，由调用者 `lease release`。
4. **后台 `record` + 手动步骤**：先 `lease acquire -v N --owner ...` 拿会话租约，再后台起 `record`（沿用租约），再逐条单步命令（都带同一 owner），最后 `lease release`。不要指望 `record` 的自动临时租约替你托管手动步骤。
5. **同一 owner 视为同一会话**：owner 相同可重入、可续租；不同 agent 必须用不同 owner（如 `opencode-<session>`、`codex-修复旅行占位`）。不要用同一个 owner 起两个并行任务。
6. **谁占着、谁在排队都看得见**：`lease status` 输出每条车道 `state`（free/busy）、`holder`（owner/用途/pid/主机/开始时间/已用/剩余/TTL）、`last`（上一次释放者、时间、reason）、`queue`（FIFO 顺序、owner、用途、等待秒数）。`lease acquire --wait` 排队时进度打到 stderr，最终 JSON 打到 stdout。
7. **崩溃兜底**：租约带 TTL，过期自动回收（释放原因记为 `expired`，下一步 `lease status` 可见）。会话租约默认 900s，正在执行的命令与 `run`/`record` 期间由后台心跳（至少每 30s）续期；agent 长时间思考/离开前用 `lease renew` 或 `lease acquire` 同 owner 重入刷新；确实怀疑对方会话已死可 `lease release -v N --force`（会记 `forced`/`reason=force`，**不要对活着的占用者用**）。
8. **排队是 FIFO**：`lease acquire --wait S` 会进队列、每 1.5s 轮询并更新等待心跳；超时退出码 `3` 并自动退出队列；等待进程死掉约 15s 后其队列项被清理。`--wait` 是阻塞命令，shell 超时要设得比等待时间长（或先用 `lease status` 看谁在用）。
9. **直接走 MuMuManager / adb 绕不过租约**：只在已持有对应车道租约的前提下使用针对**本车道实例**的直连命令；不要直连别人的实例、不要改全局 `setting`/`rotate`/`restart`/`shutdown`、不要 `create`/`clone`/`delete` 实例或改车道配置（这些是全局操作，先跟用户确认）。

### 命令

```powershell
# 现场：谁在占、用途、剩余租约、上次释放、排队名单
python <skill>\scripts\mumu.py lease status

# 会话租约（单步探索/手动流程用）：拿不到就立刻失败；--wait 300 表示最多排队 300s；--ttl 900 指定租约秒数
python <skill>\scripts\mumu.py lease acquire -v 1 --owner codex-smoke-fix --purpose "12580 验收-smoke" --wait 300 --ttl 900
python <skill>\scripts\mumu.py lease renew   -v 1 --owner codex-smoke-fix [--ttl 900]     # 手动续期（同 owner 重入 acquire 也会刷新）
python <skill>\scripts\mumu.py lease release -v 1 --owner codex-smoke-fix                # 释放，队首随即拿到
python <skill>\scripts\mumu.py lease release -v 1 --force                                # 仅用于确认持有者已死/租约卡死时人工清场

# 单步命令（必须先持有该车道的会话租约）
python <skill>\scripts\mumu.py -v 1 --owner codex-smoke-fix doctor
# run / record（自动占道；被占且没加 --wait 则退出码 3 并报出占用者）
python <skill>\scripts\mumu.py -v 1 --owner codex-smoke-fix --wait 300 --purpose "12580 验收-smoke" run scenario.json --out C:\proj\evidence\2026-smoke
```

- 退出码：`0` 成功；`2` 步骤/匹配失败等既有语义；`3` 车道被占 / 未持租约 / 排队超时 / 租约操作失败（错误 JSON 仍输出在 stdout，带 `lane` 现场）。
- 环境变量：`MUMU_LANE_DIR`（状态目录，默认 `F:\agent-workbench\Workbench\mumu-lanes`，不存在且无 F 盘工作台时退回 `~/.mumu-lanes`）、`MUMU_LANES`（覆盖 lanes，如 `0,1`）、`MUMU_INSTANCE`（默认实例号，替代 `-v`）、`MUMU_AGENT`（默认 owner，优先于 `OPENCODE_SESSION_ID`）。
- 状态目录三个文件：`config.json`（lanes、default_ttl）、`state.json`（实时租约/队列/上次释放，人工可读）、`state.lock`（1 字节 OS 文件锁，串行化状态读写）。手工改 `config.json` 前确认没人在跑；状态文件损坏时先 `lease status` 看报错，确认无人占用再删 `state.json` 重建。
- **所有 agent 必须同步到带租约的新版 `mumu.py`**：旧副本不认租约、不检查 owner，会直接绕过占道；同步由用户本人执行（见工作台规则）。

### 多实例容量（本机实测，别超配）

- 本机 15.6 GB 内存、i7-13700H；单个 MuMu 实例约占 0.9~1.5 GB 工作集、约 4.5 GB 私有提交（默认 `performance_mem.custom=4`、4 核）。**两实例同时运行时可用物理内存只剩 0.3~0.5 GB，2 条车道已是上限，不要开第 3 个实例**；内存紧时第二个实例启动可能很慢/起不来（实测一次 150s 未起，缓解后 40s 起来）。长时间不用的实例可 `MuMuManager control -v N shutdown` 省内存，下次 `mumu.py ensure` 会重新拉起（约 30s）。
- 实例 0 的 `data.vdi` 已占 **121.8 GB（非稀疏）**，**不要 `clone -v 0`**。新车道用 `MuMuManager create -v <N> -ver 15 -m` 建 mini 盘新实例（实测初始 0.094 GB、启动一次后约 0.26 GB），每个车道各自 `app install` 自己 worktree 的 APK；装包走车道租约保护。
- 两个实例可同时录屏互不干扰（实例 0/1 并发 `record` 各 3s 均 98 帧、`failed_frames=0`）。
- 所有 agent 固定用同一个 SDK adb（`find_adb()` 优先 `ANDROID_HOME/platform-tools`，当前即 `F:\agent-workbench\lingxi\Android\Sdk\platform-tools\adb.exe`）；不要用 MuMu 自带 adb，它每条命令重拉 server 会波及所有实例。

## 实机验证工作流（核心）

目标：agent 走完真实用户路径，并交出**可信、可复核**的证据。

1. **读项目 profile**：确认包名 / 启动 Activity / 首页锚点文案 / 登录态与测试数据边界 / 不可点的危险按钮。profile 在项目文档里，不在这里。
2. **选车道并占道**：先 `lease status` 看哪条车道空闲（默认实例 0、1）；单步探索用 `lease acquire -v <N> --owner <id> --purpose "<用途>" --wait <秒>` 拿会话租约；如果直接跑 `run`/`record`，它们会自动占道（被占时退出码 3，加 `--wait` 才排队）。
3. **自检**：`mumu.py -v <N> --owner <id> doctor`；前台不对或没连接就 `ensure`；确认当前是目标 App（`foreground`）。
4. **探索阶段**用单步命令（都带 `-v <N> --owner <id>`）：`ui` → `tap-text` / `type` / `key` → `wait-text` / `wait-stable` → `shot`。每一步先看控件树，找不到控件再看截图；不要连续盲点。
5. **固化场景并录制**：把验证路径写成 JSON 场景交给 `run`（见下；自动占道/沿用会话租约），它会自动录屏、按步截图、拉 logcat、生成 `result.md`。如果想后台起 `record` 再手动逐条操作，必须已经持有该车道的会话租约（`record` 沿用、结束不释放），全程同一 owner，最后 `lease release`。
6. **收尾与汇报**：`lease release -v <N> --owner <id>`；检查 `result.md` 全 PASS、`video.mp4` 帧数/时长正常且画面是目标 App；汇报时给出证据目录、关键截图与结论。失败就报失败，贴 `99_failure.png` 和 logcat，不粉饰。

### 场景 JSON 与 `run` 命令

`run` 用 Windows `PrintWindow` 只抓 MuMu 渲染窗口（不置顶、不抢焦点，MuMu 被别的窗口盖住也能录；若 MuMu 最小化会临时无激活恢复——**检测到副屏时把窗口移到副屏显示/录制**，结束隐藏移回原位置并重新最小化，只有单屏才在原位置恢复），按步骤执行；任一步失败会截 `99_failure.png` 并停止，返回码 2（租约/占道失败是返回码 3，不会执行步骤）。`run` 启动时自动占用 `-v <N>` 对应车道（空闲则占、结束释放；自己已持有会话租约则沿用不释放），忙且没加 `--wait` 直接失败；默认输出目录秒级重名会自动加 `-p<pid>` 后缀避免撞目录。产物目录：

```text
<out>/
├── video.mp4        # 整段流程录屏（截图式抓 MuMu 窗口 → ffmpeg 编 H.264；默认 30fps）
├── NN_<name>.png    # shot 步骤截图（设备侧真实像素）
├── 99_failure.png   # 仅失败时
├── logcat.txt       # 结束时的 logcat（--filter 可选）
└── result.md        # 每步 PASS/FAIL、耗时、详情、产物清单
```

```json
{
  "name": "smoke-login-and-home",
  "package": "com.example.app",
  "activity": ".ui.MainActivity",
  "record": true,
  "logcat_lines": 2000,
  "logcat_filter": "FATAL|Exception|flutter",
  "steps": [
    {"action": "launch"},
    {"action": "wait-text", "text": "首页锚点文案", "timeout": 30},
    {"action": "wait-stable", "timeout": 10, "settle": 1.0},
    {"action": "shot", "name": "home"},
    {"action": "tap-text", "text": "设置"},
    {"action": "wait-text", "text": "设置", "timeout": 10},
    {"action": "shot", "name": "settings"},
    {"action": "key", "name": "back"},
    {"action": "wait-text", "text": "首页锚点文案", "timeout": 10},
    {"action": "shot", "name": "back_home"}
  ]
}
```

支持的动作（都在 `run` 里实测）：

| action | 参数 | 说明 |
|---|---|---|
| `launch` | `package`/`activity`（可放场景顶层） | 启动 App；多 LAUNCHER 时显式给 activity |
| `wait-text` | `text`, `timeout`(15), `exact`(false), `stable`(true 时再等画面稳定) | 等某文案出现 |
| `wait-stable` | `timeout`(30), `settle`(1.5), `interval`(0.5) | 等画面哈希稳定 |
| `shot` | `name` 或 `file` | 截图存 `<out>/NN_<name>.png` |
| `tap-text` | `text`, `exact`, `index`, `dry_run` | 按文本/content-desc 点控件中心 |
| `tap` / `swipe` | `x,y` / `x1,y1,x2,y2,ms` | 坐标操作 |
| `type` | `text` | 输入文本（含中文、空格） |
| `key` | `name` | keyevent |
| `sleep` | `seconds` | 固定等待 |
| `foreground` | `expect` | 校验前台包名 |
| `logs` | `file`, `lines`, `filter`, `clear` | 中途抓一段日志 |

注意：MuMu 被其它窗口盖住或用户切去干别的都不影响录屏（只抓 MuMu 自己的窗口内容，不会录到遮挡窗口）；最小化时会临时恢复到**副屏**（没有副屏才在原位置无激活恢复），结束隐藏移回原位再最小化，不影响你的前台窗口。但**录制期间不要改变 MuMu 窗口大小/旋转屏幕/手动最小化/隐藏**，否则画面会冻结或分辨率变化。`run` 期间你可以在别的窗口正常工作。

## 录屏方案（实测结论）

> 下表命令省略了公共参数 `-v <实例号> --owner <标识>`，实际每次都要带（见〈多 agent 车道与排队租约〉）；`record`/`run` 自动占道，被占时退出码 3。

| 方案 | 命令 | 实测情况 |
|---|---|---|
| **MuMu 窗口抓屏（PrintWindow，推荐/默认）** | `mumu.py -v <N> --owner <id> record out.mp4 --duration N [--fps 30]` 或 `run` | `PrintWindow(PW_RENDERFULLCONTENT)` 抓 MuMu 渲染窗口 → ffmpeg rawvideo → H.264 MP4，默认 **30fps**（实测抓帧 12ms/帧≈82fps、整条管道 60fps，30fps 可稳定满足）；**只录 MuMu 窗口：被其它窗口遮挡/不在最前/移出屏幕也能录，不置顶、不抢焦点**；MuMu 最小化时无激活恢复到**副屏**（`EnumDisplayMonitors` 动态读当前主副屏；跨 DPI 副屏会等窗口尺寸稳定后按实际尺寸录），结束隐藏移回原位置并重新最小化；单屏无副屏时在原位置无激活恢复；`hide_window` 隐藏状态抓不到；录制中改窗口大小/旋转会导致画面冻结；不支持系统内部声音 |
| adb `screenrecord` | `mumu.py -v <N> --owner <id> record out.mp4 --method adb` | **MuMu 6.8.8.0 / Android 15 引擎实测只录到 1 帧**（`--verbose` 输出 `recorded 1 frames in N seconds`），不可用于验收；保留给其它引擎/真机 |

录屏没有声音：本机 dshow 只有麦克风输入，无立体声混音；需要声音要另装虚拟声卡或手动配置。

## 安全与现场保护

- **先占道再动手，结束就释放**：不绕过 `mumu.py` 的租约检查去直接 `adb`/`MuMuManager` 操作别人的实例；不要 `--force` 释放别人仍活跃的租约（仅确认持有者已死/租约卡死时人工清场）；退出码 3 先 `lease status` 看占用者/用途/剩余租约，再决定排队或换车道，不要换 owner 重试抢占。
- **不擅自**卸载/重装 App、`pm clear`、清除数据、退出登录；先备份 APK/记录当前状态。多车道时每个车道独立装自己 worktree 的 APK（同包名会互相覆盖），别往别人车道装包。
- 改模拟器 `setting` 前记录原值，任务结束恢复并重启实例；直接改配置/旋转/`show_window`/`hide_window` 前确认本车道租约在手，且不操作其他实例。
- 任务结束清理设备临时文件（`/sdcard/window_dump.xml` 等）和宿主临时目录；不要留一堆测试截图。释放租约（`lease release -v N --owner <id>`）；异常退出靠 TTL 自动过期。
- **不点会触发真实副作用的按钮**（发送消息、拨号、下单、支付、删除、授权），除非用户明确要求并确认测试账号。看到“拨打电话 / 发送 / 提交”这类按钮先停下来判断。
- 截图和录屏可能包含用户真实数据（聊天记录、手机号等），只保存在本地工作区和证据目录，禁止外传/上传。
- 不要假设 App 的启动 Activity 唯一；debug 包可能带 LeakCanary 等额外 LAUNCHER 入口。

## 坑（均为本机实测）

1. **adb 版本互抢**：固定同一个 adb；本机 `ANDROID_HOME` 指向 SDK platform-tools，脚本优先用它；MuMu 自带 adb 每条命令重拉 server，别和 SDK adb 混用。
2. **重启/关开实例后 `offline`**：`adb disconnect <dev>` → `adb connect <dev>`；`ensure` 已自动处理。
3. **`info -v N` 是扁平 JSON，`info -v all` 是按索引的 map**。
4. **坐标以截图实际像素为准**，不要用 `wm size`（本机 2026-12-16 实测 screencap 为 1080×1920；方向会随 rotate 改变，每次看 `doctor` 的 `screen`）。
5. **中文与 PowerShell**：PS 5.1 跑无 BOM UTF-8 脚本会把中文参数吞成乱码；用 `mumu.py`（Python 传参）或 UTF-8 BOM 脚本。不要用 `>` 重定向保存二进制/中文。
6. **`input text` 的空格**：Android 15 引擎上 `%s` 会原样输入（实测），`mumu.py type` 用 `KEYCODE_SPACE(62)` 处理空格。
7. **monkey 启动到错误页面**：debug 包存在多个 LAUNCHER Activity 时 `monkey -p pkg` 可能进调试页（如 LeakCanary）；`launch pkg --activity .ui.MainActivity` 显式指定。
8. **冷启动白屏**：本轮实测 12580 debug 包 force-stop 后白屏约 15 秒才出首帧；`wait-text` 超时给足 30~35s。
9. **白屏/切换瞬间 `uiautomator dump` 可能报 `null root node`**：等画面稳定后重试；`mumu.py ui/wait-text/tap-text` 内置重试。
10. **录屏只抓 MuMu 窗口，不怕遮挡**：`PrintWindow(flag=2)` 直接取 MuMu 渲染窗口内容（实测被顶置纯色窗口盖住时仍录到正确页面，且不切换用户前台窗口）；不要退回 gdigrab `desktop`（会录到盖在上面的窗口）或 `-i hwnd=...`（GPU 窗口抓出黑屏）。限制：`hide_window` 后抓不到；录制中改窗口大小/旋转/手动最小化会让画面冻结。MuMu 最小化时脚本会临时恢复到副屏（无副屏则原位置无激活恢复）并在结束后隐藏移回原位重新最小化；跨显示器/不同 DPI 时等待约 0.8s 让 MuMu 自适应窗口，录制分辨率可能随副屏缩放变化（内容完整）。脚本用 Per-Monitor-V2 DPI 感知，副屏坐标/尺寸动态读取。
11. **`adb screenrecord` 在 MuMu Android 15 引擎只出 1 帧**（见上）。
12. **`adb root` 不需要打开 ROOT 开关**；能否写 `/system` 只看 `system_disk_readonly`；本镜像没有 `adb remount`；改 `setting` 必须重启实例。
13. **`hide_window` 后 `screencap` / `uiautomator` 仍可用**；但窗口录屏抓不到隐藏窗口（需先 `show_window`）；最小化状态 `record`/`run` 会自动无激活恢复并在结束后还原最小化。
14. **`tool func -n screenshot` 不落 adb**，存到 `C:\Users\<用户>\Documents\MuMu共享文件夹\Screenshots\`。
15. **冷启动约 220s、热重启 18~22s**（首次开机）；`launch` 后约 15s 出现 `adb_port`。
16. **多 agent 共用：不占道会互相踩**：同一实例的 UI 操作/前台/安装包/logcat/`/sdcard/window_dump.xml`/录屏窗口（最小化恢复、移副屏、改尺寸）全部共享；`mumu.py` 默认 2 条车道（实例 0、1），所有命令必须带 `-v`（不再默认 0）和 `--owner`；单步命令先 `lease acquire`，`run`/`record` 自动占道；退出码 3 = 被占/未持租约/排队超时，先 `lease status` 看现场。旧版 `mumu.py`（同步前的安装副本）不认租约会绕过占道，所有 agent 必须用同一新版；多人/多会话并行时 owner 必须各不相同（opencode 同一会话里的多个 subagent 继承同一个 `OPENCODE_SESSION_ID`，需显式 `--owner`）。
17. **车道容量**：本机 15.6 GB 内存只够 2 个实例同时跑（实测两实例可用物理内存仅剩 0.3~0.5 GB；内存紧时第二实例可能 150s 都起不来）；**不要加第 3 条车道**。实例 0 的 `data.vdi` 已 121.8 GB 非稀疏，**不要 `clone -v 0`**；新车道用 `create -v N -ver 15 -m`（mini 盘实测 0.1~0.26 GB）。所有 agent 固定同一个 SDK adb，禁用 MuMu 自带 adb。

## 直接用命令行通道（高级操作）

> **这些命令绕过 `mumu.py` 的租约检查**：只能在已持有**对应实例**的会话租约（`lease acquire -v N`）时，对**你自己的车道实例 N** 使用；不要对别人的实例执行任何 `control`/`setting`/`app`/`tool`/`sh`/`adb` 命令；`create`/`clone`/`delete`/改 `config.json` 是全局变更，先和用户确认，不要擅自加实例或改车道（默认只 0/1 两条）。所有 agent 用同一个 SDK adb，别用 MuMu 自带 adb。

```powershell
$install = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*","HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like 'MuMu*' } | Select-Object -First 1).InstallLocation
$mgr = Join-Path $install 'nx_main\MuMuManager.exe'

& $mgr version
& $mgr info -v 0 && & $mgr info -v all
& $mgr control -v 1 launch [ -pkg com.xxx ] | shutdown | restart | show_window | hide_window      # 示例用实例 1
& $mgr control -v 1 app install -apk C:\test.apk | launch -pkg com.xxx | close -pkg com.xxx | info -pkg com.xxx
& $mgr control -v 1 tool func -n go_home | go_back | rotate | screenshot | volume_up | shake
& $mgr control -v 1 layout_window -px 100 -py 100 -sw 1600 -sh 900
& $mgr setting -v 1 -k root_permission -val true     # 改完要重启实例
& $mgr setting -v 1 -aw                              # 所有可写配置
& $mgr adb -v 1 -c input_text 中文                    # 不过端口，桥接也能用
& $mgr sh  -v 1 -c "getprop ro.product.model"
# 实例生命周期（全局变更，先和用户确认）：新建 mini 盘实例、删除实例；不要 clone -v 0（121.8 GB 非稀疏）
& $mgr create -v 2 -ver 15 -m                        # 仅当车道配置确认加入实例 2 时才建
& $mgr delete -v 7 --no_wait
```

adb 直连：`adb connect 127.0.0.1:<adb_port>`（默认 16384，多开 +32；始终以 `info` 的 `adb_port` 为准），`-s 127.0.0.1:<port>` 指定实例（需与 `info -v N` 的端口一致，别猜）。

## 参考文档

| 文件 | 内容 |
|---|---|
| `references/app-verification.md` | 实机验证方法论：感知/操作/断言/取证、等待策略、场景编写、录屏排错、证据包与汇报规范 |
| `references/adb.md` | adb 端口规则、多实例、装包/包名/Activity、debug/release 判定、备份、签名冲突、分身、hosts、Magisk（含 2026-12-16 修正） |
| `references/mumumanager-cli.md` | MuMuManager 全部子命令与参数、`info` JSON 字段、可写配置清单 |
| `references/local-setup.md` | 本机实测台账（启动耗时、输入、截图尺寸、录屏、mumu.py 验证记录） |
| `references/network-and-capture.md` | 网络桥接、ADB 远程调试、Android Studio、Charles 抓包 |
| `references/script-editor.md` | MuMu 脚本编辑器（宏/操作录制）命令语法 |
| `scripts/mumu.py` | 工具层：lease（多 agent 车道租约/排队）+ doctor/ensure/foreground/shot/ui/tap-text/tap/swipe/type/key/launch/wait-text/wait-stable/record/logs/run |

一手来源：`https://mumu.163.com/help/20240807/40912_1086360.html`（开发者须知）、`.../40912_1170006.html`（MuMuManager）、`.../20260902/win-0003.html`（脚本编辑器）、`.../40912_1164754.html`（网络桥接）。页面为 GBK。
