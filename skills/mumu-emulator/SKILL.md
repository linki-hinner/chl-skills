---
name: mumu-emulator
description: 用命令行驱动 Windows 上的网易 MuMu 模拟器做开发、自动化与实机验收：自带 scripts/mumu.py 一键完成自检、连 adb、截图、读控件树、按文字点按、输入、等待、拉日志，或用 JSON 场景跑完整流程并产出录屏/截图/日志/result.md 证据包（录屏用 PrintWindow 只抓 MuMu 窗口：被其它窗口遮挡/后台最小化也能录，不置顶不抢焦点）；同时覆盖 MuMuManager 多开实例管理、装包、配置、root、hosts、桥接、抓包、脚本编辑器。当用户提到 MuMu、模拟器、给模拟器装包/截图/录屏、实机测试、验收、复现 bug、验证 App 改动并要录屏证据、自动化点按时使用。
---

# mumu-emulator

**默认走工具层 `scripts/mumu.py`**（只依赖 Python 3 标准库；封装 MuMuManager + adb + ffmpeg，输出 JSON）。只有它没覆盖的高级操作（多开克隆、改配置、root、hosts、桥接、Magisk 等）才直接用 MuMuManager / adb，细节查 `references/`。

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
python $py doctor                       # 自检：安装目录、adb、ffmpeg、实例、前台、屏幕尺寸
python $py ensure                       # 没启动就拉起实例，等开机，disconnect/connect 重连 adb
python $py shot  C:\tmp\home.png        # 设备侧截图（exec-out PNG，真实像素尺寸）
python $py ui --find "登录"              # 控件树精简单行：文本 | 中心坐标 | bounds | flags | 类型
python $py tap-text "调试工具"           # 按文本/content-desc 找控件并点中心（--dry-run 只看不点）
python $py type "你好 world 123"         # 往聚焦输入框打字（中文、空格都支持）
python $py wait-text "系统能力" --timeout 10
python $py wait-stable --timeout 15 --settle 1.5
python $py key back                      # back/home/enter/delete/tab/... 或数字 keycode
python $py swipe 700 1100 250 1100 --ms 300
python $py launch com.xxx --activity .ui.MainActivity   # 多 LAUNCHER 的 debug 包必须显式 --activity
python $py foreground
python $py record C:\tmp\demo.mp4 --duration 10         # 只抓 MuMu 窗口（PrintWindow，被遮挡也能录，不抢焦点）
python $py logs C:\tmp\logcat.txt --lines 2000 --filter "flutter|lingxi"
python $py run scenario.json --out C:\proj\evidence\20261216-smoke   # 一次出全套证据
```

`python` 在 PowerShell 里默认控制台编码可能乱码，脚本已把 stdout 设为 UTF-8；若仍乱码先 `[Console]::OutputEncoding=[Text.Encoding]::UTF8`。

## 实机验证工作流（核心）

目标：agent 走完真实用户路径，并交出**可信、可复核**的证据。

1. **读项目 profile**：确认包名 / 启动 Activity / 首页锚点文案 / 登录态与测试数据边界 / 不可点的危险按钮。profile 在项目文档里，不在这里。
2. **自检**：`doctor`；前台不对或没连接就 `ensure`；确认当前是目标 App（`foreground`）。
3. **探索阶段**用单步命令：`ui` → `tap-text` / `type` / `key` → `wait-text` / `wait-stable` → `shot`。每一步先看控件树，找不到控件再看截图；不要连续盲点。
4. **固化场景并录制**：把验证路径写成 JSON 场景交给 `run`（见下），它会自动录屏、按步截图、拉 logcat、生成 `result.md`。或者后台起 `record`，再逐条执行命令，最后收录屏。
5. **核对证据再汇报**：检查 `result.md` 全 PASS、`video.mp4` 帧数/时长正常且画面是目标 App；汇报时给出证据目录、关键截图与结论。失败就报失败，贴 `99_failure.png` 和 logcat，不粉饰。

### 场景 JSON 与 `run` 命令

`run` 用 Windows `PrintWindow` 只抓 MuMu 渲染窗口（不置顶、不抢焦点，MuMu 被别的窗口盖住也能录；若 MuMu 最小化会临时无激活恢复——**检测到副屏时把窗口移到副屏显示/录制**，结束隐藏移回原位置并重新最小化，只有单屏才在原位置恢复），按步骤执行；任一步失败会截 `99_failure.png` 并停止，返回码 2。产物目录：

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

| 方案 | 命令 | 实测情况 |
|---|---|---|
| **MuMu 窗口抓屏（PrintWindow，推荐/默认）** | `record out.mp4 --duration N [--fps 30]` 或 `run` | `PrintWindow(PW_RENDERFULLCONTENT)` 抓 MuMu 渲染窗口 → ffmpeg rawvideo → H.264 MP4，默认 **30fps**（实测抓帧 12ms/帧≈82fps、整条管道 60fps，30fps 可稳定满足）；**只录 MuMu 窗口：被其它窗口遮挡/不在最前/移出屏幕也能录，不置顶、不抢焦点**；MuMu 最小化时无激活恢复到**副屏**（`EnumDisplayMonitors` 动态读当前主副屏；跨 DPI 副屏会等窗口尺寸稳定后按实际尺寸录），结束隐藏移回原位置并重新最小化；单屏无副屏时在原位置无激活恢复；`hide_window` 隐藏状态抓不到；录制中改窗口大小/旋转会导致画面冻结；不支持系统内部声音 |
| adb `screenrecord` | `record out.mp4 --method adb` | **MuMu 6.8.8.0 / Android 15 引擎实测只录到 1 帧**（`--verbose` 输出 `recorded 1 frames in N seconds`），不可用于验收；保留给其它引擎/真机 |

录屏没有声音：本机 dshow 只有麦克风输入，无立体声混音；需要声音要另装虚拟声卡或手动配置。

## 安全与现场保护

- **不擅自**卸载/重装 App、`pm clear`、清除数据、退出登录；先备份 APK/记录当前状态。
- 改模拟器 `setting` 前记录原值，任务结束恢复并重启实例。
- 任务结束清理设备临时文件（`/sdcard/window_dump.xml` 等）和宿主临时目录；不要留一堆测试截图。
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

## 直接用命令行通道（高级操作）

```powershell
$install = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*","HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like 'MuMu*' } | Select-Object -First 1).InstallLocation
$mgr = Join-Path $install 'nx_main\MuMuManager.exe'

& $mgr version
& $mgr info -v 0 && & $mgr info -v all
& $mgr control -v 0 launch [ -pkg com.xxx ] | shutdown | restart | show_window | hide_window
& $mgr control -v 0 app install -apk C:\test.apk | launch -pkg com.xxx | close -pkg com.xxx | info -pkg com.xxx
& $mgr control -v 0 tool func -n go_home | go_back | rotate | screenshot | volume_up | shake
& $mgr control -v 0 layout_window -px 100 -py 100 -sw 1600 -sh 900
& $mgr setting -v 0 -k root_permission -val true     # 改完要重启实例
& $mgr setting -v 0 -aw                              # 所有可写配置
& $mgr adb -v 0 -c input_text 中文                    # 不过端口，桥接也能用
& $mgr sh  -v 0 -c "getprop ro.product.model"
& $mgr create -n 3 -ver 15 ; & $mgr clone -v 0 -n 2 ; & $mgr delete -v 7
```

adb 直连：`adb connect 127.0.0.1:<adb_port>`（默认 16384，多开 +32；始终以 `info` 的 `adb_port` 为准），`-s 127.0.0.1:<port>` 指定实例。

## 参考文档

| 文件 | 内容 |
|---|---|
| `references/app-verification.md` | 实机验证方法论：感知/操作/断言/取证、等待策略、场景编写、录屏排错、证据包与汇报规范 |
| `references/adb.md` | adb 端口规则、多实例、装包/包名/Activity、debug/release 判定、备份、签名冲突、分身、hosts、Magisk（含 2026-12-16 修正） |
| `references/mumumanager-cli.md` | MuMuManager 全部子命令与参数、`info` JSON 字段、可写配置清单 |
| `references/local-setup.md` | 本机实测台账（启动耗时、输入、截图尺寸、录屏、mumu.py 验证记录） |
| `references/network-and-capture.md` | 网络桥接、ADB 远程调试、Android Studio、Charles 抓包 |
| `references/script-editor.md` | MuMu 脚本编辑器（宏/操作录制）命令语法 |
| `scripts/mumu.py` | 工具层：doctor/ensure/foreground/shot/ui/tap-text/tap/swipe/type/key/launch/wait-text/wait-stable/record/logs/run |

一手来源：`https://mumu.163.com/help/20240807/40912_1086360.html`（开发者须知）、`.../40912_1170006.html`（MuMuManager）、`.../20260902/win-0003.html`（脚本编辑器）、`.../40912_1164754.html`（网络桥接）。页面为 GBK。
