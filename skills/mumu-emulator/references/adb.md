# adb 连接与常用操作

adb 二进制**整个会话固定用一个**，不同版本交替调用会互杀 server（典型现象：每条命令都重拉 server、下一条立刻 `device not found`）。

- MuMu 自带：`<安装目录>\nx_main\adb.exe`（本机 6.8.8.0 附带 Android Debug Bridge 1.0.41）。老版本在 `<安装目录>\shell\adb.exe`，更老的 MuMu6 是 `Nemu\vmonitor\bin\adb_server.exe`。
- **优先用 SDK 的 adb**（本机 `%ANDROID_HOME%\platform-tools\adb.exe`）：`mumu.py` 依次尝试 `--adb` / `MUMU_ADB` → `ANDROID_HOME` / `ANDROID_SDK_ROOT` → PATH 的 adb → MuMu 自带。灵犀项目实测 MuMu 自带 adb 每条命令都会重拉 server，项目内统一用 SDK adb。VS Code / flutter / Android Studio 也配成同一个 adb。

## 一、连接

### 1.1 直连端口（默认方式）

```powershell
& $mgr info -v all | ConvertFrom-Json      # 取 adb_port
& $adb connect 127.0.0.1:16384
& $adb devices                              # 出现 emulator-16384 / 127.0.0.1:16384
& $adb -s 127.0.0.1:16384 shell
```

端口规则（官方 + 本机 6.8.8.0 实测）：

| 版本 | 规则 |
|---|---|
| MuMu 12 / 5.0 / **6.x（实测同规则）** | 主实例（索引 0）16384，多开 +32：16416、16448…；端口被占用则 +1（16385），但多开实例仍按 16384+32i 计算 |
| 仅 MuMu 5.0 | 首个实例 5555，多开 +2：5557、5559… |
| 桥接模式 | 地址变成 `IP:5555`，本地端口规则失效 |

本机实测：索引 0 → 16384、索引 1 → 16416，两实例可同时在线。

```text
$ adb devices
List of devices attached
127.0.0.1:16384 device
127.0.0.1:16416 device
emulator-5554   device        ← 索引 0 的另一种入口，和第一行是同一台
```

**重启/关闭实例后**，旧连接会停在 `device offline`：`adb disconnect <dev>` → `adb connect <dev>`，通常 3 秒内恢复。多开时用 `IP:端口` 指定，不要用会漂移的 `emulator-XXXX`。

GUI 查看端口：安卓设备右上角菜单 →「问题诊断 / 设备诊断」；或多开器右上角 ADB 图标。

### 1.2 走管理器（推荐给脚本）

```powershell
& $mgr adb -v 0 -c connect
& $mgr adb -v 0 -c "shell id"
& $mgr sh  -v 0 -c "getprop ro.product.model"
```

不用管端口、桥接与否都能用，多开逐个 `-v N` 即可。

### 1.3 桥接模式

开了网络桥接后 `127.0.0.1:<端口>` 连不上，设备变成局域网地址：

```powershell
& $adb devices          # 形如 10.227.84.172:5555
& $adb -s 10.227.84.172:5555 shell
```

多实例对不上号时，在实例内查 IP：设置 → 关于手机 → IP 地址，或 设置 → 网络与互联网 → 互联网 → wlan0。

### 1.4 远程调试（A 电脑连 B 电脑的模拟器）

设置中心 → 其他 → ADB 调试 →「开启本地和远程连接（不推荐）」→ 保存（需 4.0.4.3263+），然后：

```powershell
& $adb connect 192.168.1.50:16384      # 必须是真实 IP，127.0.0.1 无效
```

### 1.5 Android Studio

先按 1.1 或 1.2 把 adb 连上（或开桥接让它自动出现在设备列表），Android Studio 里 `build` 装开发包 → `attach` 调试。若 AS 用的是自己的 adb，注意 `adb kill-server` 后再连，避免两个 server 抢设备。

## 二、root

**实测：`adb root` 不需要打开设置里的 ROOT 开关。** `root_permission=false` 时执行依然得到：

```text
$ adb shell id
uid=2000(shell) gid=2000(shell) ... context=u:r:shell:s0     # 默认
$ adb root
restarting adbd as root
$ adb shell id
uid=0(root) gid=0(root) ... context=u:r:su:s0                 # 提权后
```

ROOT 开关（`root_permission`）管的是**应用层 su**：RE 文件管理器、Magisk、面具鸭弹「请求超级用户权限」时才需要它。

```powershell
& $adb -s $dev root                # 重启实例后要重跑
& $adb -s $dev shell id            # uid=0 才算提权成功
```

写 `/system` 与 root 无关，只看磁盘模式（见第九节）。`adb remount` **在本镜像不存在**：`/system/bin/sh: remount: inaccessible or not found`。

## 三、包与应用

```powershell
& $adb -s $dev install C:\xx.apk                 # 也支持多包 .apks：install-multiple
& $adb -s $dev uninstall com.xxx                 # 注意：要包名，不是 apk 路径（官方文档写成 apk 路径是错的）
& $adb -s $dev shell pm list packages            # 全部
& $adb -s $dev shell pm list packages -3         # 第三方
& $adb -s $dev shell pm list packages -s         # 系统
& $adb -s $dev shell dumpsys window | findstr mCurrentFocus   # 当前前台
& $adb -s $dev shell cmd package resolve-activity --brief com.xxx
& $adb -s $dev shell am start -n com.xxx/.MainActivity
& $adb -s $dev shell am start -W -n com.xxx/.MainActivity     # 带启动耗时
& $adb -s $dev shell am force-stop com.xxx
& $adb -s $dev shell pm clear com.xxx            # 清数据
& $adb -s $dev shell dumpsys package com.xxx | findstr version
```

拿不到 Activity 名时：`adb logcat ActivityManager:I *:s | findstr cmp`，然后启动应用，看 `cmp=包名/Activity`。

### 判断装的是 debug 包还是 release 包

```powershell
& $adb -s $dev shell "dumpsys package com.xxx | grep -m1 'flags=\['"
```

- `flags=[ DEBUGGABLE ... ]` → **debug 包**：可挂调试器（Flutter 的 `flutter attach`、Dart VM service、断点）都依赖这个标志
- 没有 `DEBUGGABLE` → **release 包**：只能当黑盒跑，任何需要调试器的能力都不可用

`versionName` 与本地工程对不上时，多半是别人构建的包。处理前先备份，别直接覆盖。

### 备份已安装的 APK

已安装应用的 APK 在 `/data/app/...`，普通权限读不到，要先 root：

```powershell
& $adb -s $dev root
$path = (& $adb -s $dev shell "pm path com.xxx") -replace '^package:','' -replace "`r",''
& $adb -s $dev pull $path D:\tmp\com.xxx-backup.apk
```

### 签名不同不能覆盖安装

`install -r` 只在签名一致时可用。换成别人签名的包（release 签名 vs 本机 debug 签名）会直接失败：

```
INSTALL_FAILED_UPDATE_INCOMPATIBLE: Package com.xxx signatures do not match
```

处理顺序：**备份 APK → `uninstall` → 安装新包**。卸载会清掉应用数据（登录态、缓存），确认可以丢再动手。

### 应用分身（同一个 App 多开）

Android 多用户实现，包名相同，靠 `--user` 区分：主用户 `0`，分身 `10`、`11`、`12`…

```powershell
& $adb -s $dev shell "am start-user 10 && am start --user 10 com.speedsoftware.rootexplorer/.RootExplorer"
& $adb -s $dev shell am force-stop --user 10 com.xxx
& $adb -s $dev shell pm uninstall --user 10 com.xxx
& $adb -s $dev shell pm install-existing --user 10 com.xxx   # 恢复分身
```

## 四、输入与屏幕

```powershell
& $adb -s $dev shell input keyevent 3              # HOME（4=返回, 187=任务, 26=电源, 224=亮屏）
& $adb -s $dev shell input text hello              # ASCII 直接可用
& $adb -s $dev shell input text 中文测试abc         # 中文在 Android 15 引擎上也实测可用
& $mgr adb -v 0 -c input_text 中文可以              # 编码敏感时的替代路径
# 空格：Android 15 引擎上 `input text "a b"` 或 %s 都不会变成空格（实测 %s 原样输入）；
# 用 mumu.py type（逐段 input text + keyevent 62 KEYCODE_SPACE），或手动 input keyevent 62
& $adb -s $dev shell input tap 540 960
& $adb -s $dev shell input swipe 540 1400 540 400        # 默认 100ms
& $adb -s $dev shell input swipe 540 1400 540 400 800    # 指定滑动时长
& $adb -s $dev shell input swipe 540 960 540 960 1500     # 起终点相同 = 长按
& $adb -s $dev shell wm size                        # base 尺寸（可能被 override 覆盖）
& $adb -s $dev shell settings put global development_settings_enabled 0   # 关开发者模式
```

**中文的坑不在 adb，在调用方**：PowerShell 5.1 执行无 BOM 的 UTF-8 `.ps1` 会把中文参数变成乱码（实测变成 `涓枃娴嬭瘯`）。用 Python / Node 调 adb，或脚本存 UTF-8 with BOM。

**找控件别猜坐标**：

```powershell
& $adb -s $dev shell uiautomator dump /sdcard/ui.xml
& $adb -s $dev pull /sdcard/ui.xml D:\tmp\ui.xml
# 解析 node 的 text / resource-id / bounds / focused；focused="true" 说明输入框已就绪
```

坐标基准用**截图的像素尺寸**（本机 1920×1080），不是 `wm size` 的 `Physical size`（本机 1080×1920）。`tool func -n rotate` 会翻转 override 尺寸。

## 五、文件与共享文件夹

```powershell
& $adb -s $dev push C:\test.apk /data/local/tmp/
& $adb -s $dev pull /data/local/tmp/test.apk D:\tmp\
```

路径必须落到具体目录（`C:\` 根目录会失败，用 `C:\Users\<你>\Downloads\`）。

不想走 adb 时用**共享文件夹**：GUI「更多工具 → 共享文件夹」；本机路径 `C:\Users\<用户名>\Documents\MuMu共享文件夹`，实例内一般在 `/storage/emulated/0/` 附近可见。

## 六、截图 / 录屏

日常直接用 `mumu.py shot` / `mumu.py record` / `mumu.py run`（内部处理输出路径、窗口抓取和证据目录）。原始 adb 命令：

```powershell
& $adb -s $dev shell screencap -p /sdcard/shot.png
& $adb -s $dev pull /sdcard/shot.png D:\tmp\shot.png      # 实测 2026-12-16 为 1080x1920 PNG

& $adb -s $dev shell screenrecord --time-limit 10 /sdcard/v.mp4   # 到点自停，不用 Ctrl+C
& $adb -s $dev pull /sdcard/v.mp4 D:\tmp\v.mp4
```

**录屏实测（MuMu 6.8.8.0 / Android 15 引擎，2026-12-16）**：`adb shell screenrecord` 无论 3s 还是 5s，`--verbose` 都只输出 `recorded 1 frames`，落盘 MP4 只有 1 帧（`ffprobe -count_frames` 为 1，时长 0），**不能用于验收**。可靠方式是 PC 侧 `mumu.py record` / `run`：PrintWindow 只抓 MuMu 渲染窗口（被其它窗口遮挡或最小化也能录、不抢焦点），见 `references/app-verification.md`。

**PowerShell 注意**：`adb exec-out screencap -p > x.png` 在 PS 5.1 里会被写成 UTF-16 而损坏 PNG。要一步到位就用 `cmd /c "adb -s <dev> exec-out screencap -p > D:\tmp\shot.png"`，否则走「先落盘再 pull」。

## 七、设备信息

```powershell
& $adb -s $dev shell getprop ro.product.model       # 型号
& $adb -s $dev shell getprop ro.product.brand       # 品牌
& $adb -s $dev shell getprop ro.product.board       # 处理器型号
& $adb -s $dev shell getprop ro.build.version.release  # 安卓版本
& $adb -s $dev shell dumpsys SurfaceFlinger | findstr "GLES"   # 渲染引擎
```

## 八、ABI

```powershell
# 当前实际跑的 ABI
& $adb -s $dev shell pm dump com.xxx | findstr primaryCpuAbi
```

支持 `armeabi-v7a`、`arm64-v8a`、`x86`、`x86_64`。默认选 so 数量最多的架构；数量相同时按 `x86_64 → x86 → arm64-v8a → armeabi-v7a`。

强制指定：编辑实例内 `/data/system/etc/mumu-configs/abi-select-android12.config`，末行加 `<包名> armeabi-v7a # <注释>`，重启实例生效（可用 RE 文件管理器改）。

## 九、改 hosts（实测全流程）

前提只有一条：**`system_disk_readonly=false` + 重启**。root 不强制（`adb root` 本身就能提权），`adb remount` 在这个镜像不存在。

判定标准：

```text
# 只读盘（system_disk_readonly=true）
$ mount | grep ' / '
/dev/block/sda6 on / type ext4 (ro,seclabel,noatime)
$ touch /system/x            → Read-only file system
$ echo x >> /system/etc/hosts → can't create ...: Read-only file system

# 可写盘（false 并重启后）
$ mount | grep ' /system '
/system on ... overlay (rw,seclabel,relatime,lowerdir=/system,upperdir=/mnt/scratch/upperdir,...)
$ touch /system/x            → 成功（-rw-rw-rw-）
```

操作：

```powershell
& $mgr setting -v 0 -k system_disk_readonly -val false
& $mgr control -v 0 restart
& $adb disconnect 127.0.0.1:16384 ; & $adb connect 127.0.0.1:16384
& $adb -s $dev root
& $adb -s $dev pull /system/etc/hosts D:\hosts_backup.txt          # 备份（实测 56 字节）
& $adb -s $dev push D:\hosts /system/etc/hosts                     # 直接覆盖
& $adb -s $dev shell "tail -3 /system/etc/hosts"                   # 校验
```

一行版（引号别丢）：

```powershell
& $adb -s $dev shell "echo '10.0.0.5 api.example.com' >> /system/etc/hosts"
```

GUI 路线：RE 文件管理器把根目录 r/o 改 r/w → 编辑 `/system/etc/hosts`。改前备份。

装 CA 证书同理：`push <hash>.0 /system/etc/security/cacerts/` + `chmod 664` + 重启（多开/新建实例要各自装）。

## 十、Magisk

1. 可写系统盘 + 开 root + 重启
2. 装 `Kitsune Mask`（或「面具鸭」），授权超级用户 → Magisk 页右侧安装 →「直接安装」→ `All done!` → **手动**重启实例（模拟器不支持应用内重启）
3. 出现异常状态：RE 文件管理器删 `/system/xbin/su` 及 `/system/app` 下两个 SuperUser 文件后重启；仍异常再执行

```powershell
& $adb -s $dev shell su -c "mount --bind /system /system"
& $adb -s $dev shell su -c "rm -rf /system/bin/su"
& $adb -s $dev shell su -c "umount -l /system"
```

4. 「面具鸭」装自定义版本：把 Magisk apk 放进共享文件夹 → 剪切到 `/storage/emulated/0/` → 输入 `m` → `1` → `x` → 输入 `/storage/emulated/0/Magisk-v25.2.apk`

注意：删掉 MuMu 自带 `su` 不可恢复，之后超级用户全部由 Magisk 接管。
