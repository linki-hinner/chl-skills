---
name: mumu-emulator
description: 用命令行驱动网易 MuMu 模拟器（MuMu Player 12 / MuMu 5.0 / 6.x，Windows）做开发与自动化：MuMuManager.exe 管理多开实例（启停/克隆/改名/导入导出/布局）、定位 adb 端口并连接、装卸载应用、截图录屏、点按滑动输入、改机与分辨率/帧率/性能配置、root 与 Magisk、网络桥接与 ADB 远程调试、改 hosts、Charles 抓包、MuMu 脚本编辑器（宏/操作录制）语法、Android Studio 调试。当用户提到 MuMu、MuMuManager、模拟器多开、在模拟器里跑点按脚本或自动化、连模拟器 adb、给模拟器装包/截图、给模拟器抓包或改 hosts、批量起模拟器、模拟器改机时使用。
---

# mumu-emulator

MuMu 模拟器的一切操作都走两条命令行通道：

- **`MuMuManager.exe`**（装目录 `nx_main\` 下）——实例级控制：启停、克隆、配置、装应用、发按键、取信息，返回 JSON。能覆盖 GUI 能做的绝大多数事，**多开批量操作只走它**。
- **`adb`**（同目录自带 `adb.exe`）——实例内部：shell、文件、截图、录屏、包管理。

多数任务两条都用：先 `MuMuManager` 拿 `adb_port` / 改配置，再 `adb` 进系统干活。

## 何时使用

- 要在 MuMu 里自动点按、跑脚本、批量多开、挂机
- 要连 MuMu 的 adb（本机、局域网、桥接、Android Studio）
- 要给模拟器装包、截图、录屏、传文件、清数据
- 要改模拟器配置：分辨率、帧率、CPU/内存、机型、root、磁盘可写
- 要给模拟器改 hosts、装证书、Charles 抓包、开桥接
- 要写 MuMu 脚本编辑器（宏/操作录制）的脚本

## 0. 定位安装目录与自检

安装路径因版本而异（`C:\Program Files\Netease\MuMu`、`...\MuMuPlayer-12.0`、`D:\...`）。**不要猜路径，从注册表取**：

```powershell
$install = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue |
  Where-Object { $_.DisplayName -like 'MuMu*' } | Select-Object -First 1).InstallLocation
$mgr = Join-Path $install 'nx_main\MuMuManager.exe'
$adb = Join-Path $install 'nx_main\adb.exe'

& $mgr version                       # {"version":"6.8.8.0"}
& $mgr info -v all | ConvertFrom-Json   # 全部实例；未启动的实例没有 adb_port
```

定位失败时的兜底路径：`C:\Program Files\Netease\MuMu\nx_main\`、`C:\Program Files\Netease\MuMuPlayer-12.0\shell\`、`X:\Program Files\Netease\MuMu Player 12\nx_main\`。同目录 `mumu-cli.exe` 与 `MuMuManager.exe` 是同一功能（实测版本一致）。

选实例一律用**索引 `-v N`**（`-v 0` 主实例；`-v 3,5,6` 多选；`-v all` 全部），不要用名字或窗口标题。

## 1. 最常用的 20 条

```powershell
& $mgr info -v 0                                   # 实例信息（含 adb_port / 是否启动）
& $mgr control -v 0 launch -pkg com.miHoYo.Yuanshen # 启动实例并自动拉起应用
& $mgr control -v 0 shutdown / restart
& $mgr control -v 0 app install   -apk C:\test.apk  # 支持 apk/xapk/apks
& $mgr control -v 0 app launch    -pkg com.xxx
& $mgr control -v 0 app close     -pkg com.xxx
& $mgr control -v 0 app info      -pkg com.xxx      # running / stopped / not_installed
& $mgr control -v 0 tool func -n go_home            # 也支持 go_back/rotate/screenshot/volume_*/shake...
& $mgr control -v 0 tool downcpu -c 50              # 限 CPU 50%
& $mgr control -v 0 tool location -lon 114.1 -lat 23
& $mgr control -v 0 layout_window -px 100 -py 100 -sw 1600 -sh 900
& $mgr setting -v 0 -k root_permission -val true    # 改配置（改完要重启实例）
& $mgr setting -v 0 -aw                             # 列出全部可写配置
& $mgr adb -v 0 -c input_text hello                 # 走 adb 的快捷命令
& $mgr adb -v 0 -c go_home
& $mgr adb -v 0 -c "shell pm list packages -3"
& $mgr sh  -v 0 -c "getprop ro.product.model"       # 等价 adb shell（新版本才有）
& $mgr create -n 3 -ver 15                          # 批量建实例
& $mgr clone -v 0 -n 2 ; & $mgr delete -v 7
```

完整子命令与参数见 `references/mumumanager-cli.md`。

## 2. 连 adb（最容易踩坑的一步）

**不要硬编码端口**，但心里要有默认值：本机实测 6.8.8.0（Android 15 引擎）仍是老规则，索引 0 → `16384`，索引 1 → `16416`（+32）。

| 版本 | 规则 |
|---|---|
| MuMu 12 / 5.0 / 6.x（实测） | 索引 0 → 16384，多开 +32（16416、16448…）；端口被占用则 +1 |
| 仅 5.0 新增模式 | 0 号 5555，多开 +2（5555、5557…） |
| 桥接模式 | 变成局域网 `IP:5555`，本地端口规则失效 |

正确做法：实例跑起来后读 `info` 的 `adb_port`。

```powershell
& $mgr info -v 0                       # 单实例返回「扁平」JSON：直接取 .adb_port
& $mgr info -v all                     # 全部实例返回 map：{"0":{...},"1":{...}}
& $adb connect 127.0.0.1:16384
& $adb devices                         # 同一实例会出现两行：127.0.0.1:16384 和 emulator-5554
& $adb -s 127.0.0.1:16384 shell
```

实测要点：

- 实例没启动时 `info` 里**没有** `adb_port`；`launch` 后约 15s 出现端口，30s 左右 `is_android_started=true`。
- **重启/关闭后旧连接变 `device offline`**：`adb disconnect 127.0.0.1:16384` → `adb connect 127.0.0.1:16384`，或等几秒重试。别把 offline 当成没 root。
- `emulator-5554` 与 `127.0.0.1:16384` 是同一实例，`-s` 用哪个都行；多开时用 `IP:端口`（emulator 编号会漂）。
- 不想管端口就用 `& $mgr adb -v N -c "..."` / `& $mgr sh -v N -c "..."`（桥接模式同样有效）。

抓包 / 桥接 / 远程调试 / Android Studio 连法见 `references/network-and-capture.md`。

## 3. 截图与录屏

```powershell
# 截图（先落盘再 pull，最稳）
& $adb -s $dev shell screencap -p /sdcard/shot.png
& $adb -s $dev pull /sdcard/shot.png D:\tmp\shot.png     # 实测 1920x1080 PNG，约 1.8 MB

# 录屏（--time-limit 到点自停；不加则前台阻塞，Ctrl+C 结束）
& $adb -s $dev shell screenrecord --time-limit 10 /sdcard/v.mp4
& $adb -s $dev pull /sdcard/v.mp4 D:\tmp\v.mp4
```

**坐标基准以截图实际像素为准，别用 `wm size`**：本机 `wm size` 报 `Physical size: 1080x1920`（竖屏基准），但显示被 override 成 `real 1920 x 1080`（`dumpsys display | grep mOverrideDisplayInfo`），screencap 出来也是 1920×1080。`tool func -n rotate` 会在这两个方向间切换（实测 override 随之改变），旋转后必须重新读尺寸。

`tool func -n screenshot` 是模拟器自带截图，**不落 adb**：实测存到 `C:\Users\<用户>\Documents\MuMu共享文件夹\Screenshots\MuMu-YYYYMMDD-HHmmss-SSS.png`。

`hide_window` 后 screencap / uiautomator 仍可用（实测），适合后台批量跑。

改分辨率：`setting -k resolution_mode` / `resolution_width.custom` / `resolution_height.custom` / `resolution_dpi.custom`，改完重启。

## 4. 输入与自动化

- `adb shell input tap X Y` / `input swipe X1 Y1 X2 Y2 TIME`（起终点相同即长按）/ `input text abc` / `input keyevent 4`
- **中文实测可用**：`adb shell input text 中文测试abc` 在本机 Android 15 引擎上完整写进了输入框（官方文档说"不支持中文"，已过时）。但**PowerShell 5.1 跑无 BOM 的 UTF-8 `.ps1` 会把中文参数吞成乱码**——实测踩过：同样的命令在 `.ps1` 里变成 `涓枃娴嬭瘯`。批量脚本用 Python / Node 调 adb，或把脚本存成 UTF-8 with BOM。
- 不想碰编码：`& $mgr adb -v N -c input_text 中文`、`& $mgr sh -v N -c "input text 中文"` 都实测可用。
- 写自动化脚本前先用 `adb shell uiautomator dump /sdcard/ui.xml` + `pull` 拿节点树（含 `text`/`resource-id`/`bounds`/`focused`），比盲猜坐标可靠；`focused="true"` 可确认输入框是否真的拿到焦点。
- 复杂流程不要堆 adb：用 MuMu 自带**脚本编辑器**（宏/操作录制），语法见 `references/script-editor.md`；它支持 `tap/swipe/touchdown/touchmove/touchup`、循环、函数、`isrunning`、`setscreenscale` 等。

## 5. 需要 root / 改系统文件的场景

实测结论和官方文档不一致，按这个来：

- **`adb root` 不需要打开设置里的 ROOT 开关**：`root_permission=false` 时执行 `adb root` 照样得到 `uid=0(root)`（context `u:r:su:s0`）。那个开关管的是**应用层 su**——RE 管理器、Magisk、面具鸭申请超级用户时弹的授权框。
- **能不能写 `/system` 只看 `system_disk_readonly`**：为 `true` 时 `/system` 是 ro ext4，root 也报 `Read-only file system`；改成 `false` 并重启后 `/system` 变成 overlay rw，可直接写（实测建文件、改 hosts 成功）。
- **`adb remount` 在这个镜像上不存在**（`/system/bin/sh: remount: inaccessible or not found`），不要照抄官方教程的那一步；可写盘模式下本来就已经 rw。

```powershell
# 只想提权：一条就够（重启后要重跑）
& $adb -s $dev root ; & $adb -s $dev shell id          # uid=0(root)

# 要写 /system（改 hosts、装证书）
& $mgr setting -v 0 -k system_disk_readonly -val false
& $mgr control -v 0 restart
& $adb disconnect 127.0.0.1:16384 ; & $adb connect 127.0.0.1:16384   # 重启后旧连接是 offline
& $adb -s $dev root
& $adb -s $dev pull /system/etc/hosts D:\hosts.bak      # 先备份
& $adb -s $dev push D:\hosts /system/etc/hosts          # 直接覆盖即可，不需要 remount
```

- 改 hosts：`push` 到 `/system/etc/hosts`，先 `pull` 备份（实测往返正常）
- 装 CA 证书：`push` 到 `/system/etc/security/cacerts/`，`chmod 664`，重启
- 装 Magisk：`Kitsune Mask` 或「面具鸭」，装完必须手动重启；自带 `su` 冲突时删 `/system/xbin/su` 与 `/system/app` 下 SuperUser 相关文件
- 细节与命令原文见 `references/adb.md`、`references/network-and-capture.md`

## 6. 坑

> 1-6、8-9、13-14 为本机实测；7（`>` 重定向）、10-12（桥接 / UU / 应用分身）来自经验与官方文档。

1. **重启/关开实例后 adb 变 `device offline`**：先 `disconnect` 再 `connect`，或等几秒。这是最高频的「明明开了却连不上」的原因。
2. **`info -v N` 与 `info -v all` 返回结构不同**：单个是扁平对象（`$j.adb_port`），全部是按索引的 map（`$j.'0'.adb_port`）。拿错层级就永远是空。
3. **别硬编码端口**：默认 16384 / 16416，但被占用会 +1；始终以 `info` 的 `adb_port` 为准。
4. **`adb remount` 不存在**；写 `/system` 靠 `system_disk_readonly=false` + 重启。
5. **`adb root` 与 ROOT 开关是两件事**：提权不用开关，应用内 su 才需要。
6. **改完 `setting` 必须重启实例**（分辨率、桥接、磁盘、root 开关都是）。
7. **PowerShell 的 `>` 重定向会污染二进制**（默认 UTF-16）。截图/导出用 `pull`，或 `cmd /c "adb exec-out screencap -p > x.png"`。
8. **PowerShell 5.1 跑无 BOM 的 UTF-8 `.ps1` 会让中文参数变乱码**，且 adb 的 stderr 进度信息在 `$ErrorActionPreference='Stop'` 下会被当成异常中断脚本。中文/复杂脚本用 Python 或 Node。
9. **`wm size` 不等于当前显示尺寸**：本机 base 1080×1920，override 后 1920×1080；坐标按截图尺寸算。
10. **开了网络桥接，`adb connect 127.0.0.1:<端口>` 就不通**：设备变成 `IP:5555`，用 `adb devices` 里的地址，或 `MuMuManager adb -v N`。
11. **UU 加速器（进程模式）会掐断 adb**：节点模式改「路由模式」，或结束后台 adb 进程再连。
12. **应用分身（多开同一应用）包名相同**，必须 `--user <id>`：主用户 0，分身 10、11、12…
13. **时间预期**：冷启动（首次/重启电脑后）约 220s，热重启 18~22s，第二实例冷启约 30s。轮询 boot 的超时别给 60s。
14. **安装目录不要写死**，注册表 `InstallLocation` 为准（目录名版本间会变：`shell\` vs `nx_main\`）。

## 7. 参考文档索引

| 文件 | 内容 |
|---|---|
| `references/mumumanager-cli.md` | 全部子命令与参数、`info` JSON 字段、可写配置项清单 |
| `references/adb.md` | 端口规则、多实例、装包/包名/Activity、debug/release 包判定、备份已安装 APK、签名冲突处理、截图录屏、ABI、分身 UserId、hosts、Magisk |
| `references/network-and-capture.md` | 网络桥接、ADB 远程调试、Android Studio、Charles 抓包与证书、UU 坑 |
| `references/script-editor.md` | MuMu 脚本编辑器完整命令语法、组合示例、错误提示 |
| `references/local-setup.md` | 本机实测记录：启动耗时、多开端口、root/磁盘、截图路径、中文输入、`info` 结构差异 |

一手来源：`https://mumu.163.com/help/20240807/40912_1086360.html`（开发者须知）、`.../40912_1170006.html`（MuMuManager 命令行）、`.../20260902/win-0003.html`（脚本编辑器）、`.../40912_1164754.html`（网络桥接）、`.../40912_1174291.html`（Charles）。页面是 GBK，抓取时按 GBK 解码。
