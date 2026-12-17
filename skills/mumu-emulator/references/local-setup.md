# 本机实测记录（2026-11-26 首测；2026-12-16 复验，MuMu 6.8.8.0 / Android 15 引擎）

本文件是 `mumu-emulator` 的实验台账：哪些是在这机器上真跑出来的，哪些还是官方文档转述。版本升级或换机器后请重跑一遍关键项。

> 2026-12-16 复验新增：`scripts/mumu.py` 工具层全部子命令、`run` 场景与证据包、ffmpeg 窗口录屏、adb 选择冲突、冷启动白屏时长。最新结论见〈六〉；与旧条目冲突处以〈六〉为准。

## 一、环境

```powershell
Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" |
  Where-Object { $_.DisplayName -like 'MuMu*' } |
  Select-Object DisplayName, DisplayVersion, InstallLocation
```

```
DisplayName     : MuMu模拟器
DisplayVersion  : 6.8.8.0
InstallLocation : C:\Program Files\Netease\MuMu
```

| 项 | 值 |
|---|---|
| 管理器 / adb | `nx_main\MuMuManager.exe`、`nx_main\mumu-cli.exe`（同版本）、`nx_main\adb.exe`；本机 `ANDROID_HOME=F:\agent-workbench\lingxi\Android\Sdk`，`mumu.py` 优先用 SDK 的 `platform-tools\adb.exe`（见〈六〉） |
| 管理器版本 | `{"version": "6.8.8.0"}` |
| 主程序（nx_main） | 1.8.8.5891 |
| 安卓引擎 | `mumu15` → Android 15.0，引擎 15.8.8.5893，目录 `nx_device\15.0\` |
| 自带 adb | 1.0.41 / 36.0.0-13206524 |
| 实例虚拟机目录 | `vms\MuMuPlayer-15.0-0`（命名 `MuMuPlayer-<android>-<index>`） |
| 共享文件夹 | `C:\Users\<用户名>\Documents\MuMu共享文件夹`（内含 `Screenshots\`） |
| 桥接驱动目录 | `C:\Program Files\MuMuVMMVbox\Hypervisor` |
| 虚拟硬件 | V2364A / vivo / Android 15 / x86_64 / Adreno 640 / GLES 3.2 |
| 当前显示（2026-12-16） | `screencap` 1080×1920（竖屏；`wm size` 报 Physical 1080x1920）；早期快照为 override 1920×1080，`rotate` 会在两方向切换，坐标以 `doctor`/`shot` 当时输出为准 |

管理器子命令（`MuMuManager.exe -h`）：`version, info, create, clone(copy), upgrade, delete, rename, import, export, control, setting, adb, simulation, sort, driver, log, sh, main`。官方文档页只写到 `setting` + `adb`，其余是较新版本新增的。

## 二、实测过的（结论可直接用）

### 1. 启动耗时（重要，决定轮询超时）

| 场景 | 实测 |
|---|---|
| 首次冷启动（实例 0，开机后第一次） | **约 220 s** |
| 热重启（`control restart`） | **18~22 s** |
| 第二实例冷启动（引擎已在内存） | **约 30 s** |
| `launch` 后 `adb_port` 出现 | 约 15 s |
| `create` 一个实例 | 约 1 s（返回 `{"1":{"errcode":0,"errmsg":""}}`） |

`launch`/`restart` 返回 `{"errcode":0,"errmsg":""}` 只代表控制指令被接受，**必须轮询 `is_android_started`**。

### 2. `info` 两种返回结构

```text
$ MuMuManager.exe info -v 0        → {"adb_port":16384,"index":"0",...}         # 扁平
$ MuMuManager.exe info -v all      → {"0":{...},"1":{...}}                      # 按索引 map
```

踩过的坑：按 `info -v 1` 的结果去 `.get("1")`，拿到空值，误判"实例没启动"。未启动时字段只有 `android_version / created_timestamp / disk_size_bytes / error_code / hyperv_enabled / index / info_source / is_android_started / is_main / is_process_started / name`，`adb_*` 全缺。

### 3. 多开与端口

```text
$ adb devices
127.0.0.1:16384 device     # 索引 0
127.0.0.1:16416 device     # 索引 1（+32，实测符合老规则）
emulator-5554   device     # 索引 0 的别名入口
```

`emulator-5554` 与 `127.0.0.1:16384` 是同一实例；`mgr adb -v 1 -c "shell getprop ro.product.model"` 与 `adb -s 127.0.0.1:16416 ...` 返回一致（`V2364A`）。两实例可同时截图、同时 shell。

### 4. 重启后 adb 状态

`control restart` 之后，旧连接立刻变 `device offline`；`adb root` 会报 `unable to connect for root: device offline`。执行 `adb disconnect <dev>` + `adb connect <dev>`，约 3 秒恢复 `device`。**不要把它误判成 root 失败。**

### 5. 截图 / 录屏

| 项 | 实测 |
|---|---|
| `screencap -p` | 2026-12-16：PNG **1080×1920**（竖屏）约 0.5 MB；早期横屏快照 1920×1080 约 1.86 MB |
| `screenrecord`（2026-12-16 更正） | **不可用**：3s/5s 都只录到 1 帧（`--verbose`: `recorded 1 frames in N seconds`，ffprobe `nb_read_frames=1`、duration 0）。录屏改用 ffmpeg 抓 MuMu 窗口（〈六〉） |
| `tool func -n screenshot` | 存到 `Documents\MuMu共享文件夹\Screenshots\MuMu-20261126-160355-307.png` |
| `hide_window` 后 `screencap` | 仍正常（文件 34 KB） |
| `tool func -n rotate` | override 在 `1920x1080` ↔ `1080x1920` 间切换，`wm size` 的 Physical 不变 |

### 6. push / pull

23 字节文本往返（`push` → `/sdcard/Download/` → `pull`）字节完全一致；中文内容无碍。

### 7. 文本输入（含中文）

目标：设置搜索框（`search_src_text`，`uiautomator dump` 确认 `focused="true"`）。

| 方式 | 结果 |
|---|---|
| `adb shell input text hello123` | `hello123` ✅ |
| `MuMuManager adb -v 0 -c input_text 中文测试abc` | `中文测试abc` ✅ |
| `adb shell input text 中文测试abc` | `中文测试abc` ✅（官方文档"不支持中文"已过时） |
| `input text "你好%sworld"`（2026-12-16） | 输入框显示 `你好%sworld`：`%s` **不会**变空格（原样输入）。`mumu.py type` 对空格逐段发 `input keyevent 62`（`你好 world 123` ✅） |
| `MuMuManager sh -v 0 -c "input text 中文sh"` | `中文sh` ✅ |
| PowerShell 5.1 跑无 BOM UTF-8 `.ps1` 传中文 | ❌ 参数变 `涓枃娴嬭瘯`（脚本被按 GBK 读） |

### 8. root 与系统盘

| 场景 | 实测结果 |
|---|---|
| 默认（`root_permission=false`） | `adb shell id` → `uid=2000(shell)`，`context=u:r:shell:s0` |
| `root_permission=false` 时 `adb root` | **成功** → `uid=0(root)`，`context=u:r:su:s0` |
| `root_permission=true` 时 `adb root` | 成功，同上 |
| `adb remount` | ❌ `/system/bin/sh: remount: inaccessible or not found` |

结论：ROOT 开关只影响**应用层 su**，adb 提权不需要它。

### 9. 只读盘 vs 可写盘

```text
# system_disk_readonly = true（默认）
/dev/block/sda6 on / type ext4 (ro,seclabel,noatime)
touch /system/mumu_ro_test        → Read-only file system
echo x >> /system/etc/hosts       → can't create ...: Read-only file system

# system_disk_readonly = false（重启后）
/system on ... overlay (rw,seclabel,relatime,lowerdir=/system,upperdir=/mnt/scratch/upperdir,...)
touch /system/mumu_ro_test        → -rw-rw-rw- 1 root root  0 ...
```

改 hosts 实测可行：`pull` 备份 56 字节 → `echo '10.1.2.3 mumu.lab.test' >> /system/etc/hosts` → `tail` 确认 → `push` 还原 → 再确认。全程不需要 remount。

### 10. 应用控制 / 焦点验证

```text
$ mgr control -v 0 app launch -pkg com.android.settings   → {"errcode":0,"errmsg":""}
$ mgr control -v 0 app info   -pkg com.android.settings   → {"state":"running"}
$ adb shell dumpsys window | grep mCurrentFocus            → ...Settings$NetworkDashboardActivity
$ mgr control -v 0 app close  -pkg com.android.settings   → {"errcode":0,"errmsg":""}
$ mgr control -v 0 app info   -pkg com.android.settings   → {"state":"stopped"}
$ mgr adb -v 0 -c go_home                                  → 前台回到 app.lawnchair
```

`app info -i` 会列出系统应用，字段含 `app_name / version / version_code`，另有 `active` 表示当前前台包名。`app info -pkg 不存在` → `{"state":"not_installed"}`。

### 11. 改机读取

`& $mgr simulation -v 0 -sk imei`（不带 `-sv`）→ `{"imei": ""}`，空值表示未被覆盖。

### 12. 收尾动作（实验后已执行）

- `root_permission` 与 `system_disk_readonly` 已恢复为 `false` / `true`
- 索引 1 已 `shutdown` + `delete`，`info -v all` 仅剩索引 0
- 实例 0 已 `shutdown`（回到实验前未运行状态）
- 模拟器内 `/sdcard` 测试文件、`Documents\MuMu共享文件夹\Screenshots` 下的实验截图已删
- `/system/etc/hosts` 已还原
- 副作用：实例 0 磁盘占用从 254 MB 涨到约 565 MB（启动/配置变更产生）

## 三、尚未实测（仍是文档转述）

- 网络桥接（`net_bridge_*` 配置、桥接后 `IP:5555` 连法、驱动卸载命令）
- ADB 远程调试（跨机）
- Charles 抓包全流程与 CA 证书安装（`/system/etc/security/cacerts`）
- Magisk / 面具鸭安装
- MuMu 脚本编辑器真机执行（语法表来自官方文档）
- `app install`（手头没有 apk 可装）
- `tool downcpu` / `location` / `gyro`、`clone` / `export` / `import`、`upgrade`、`driver`、`sort` 的实际效果
- Android Studio attach

## 四、已读的官方文档页

| 页面 | URL 后缀 |
|---|---|
| 开发者须知（adb 命令汇总 / ABI） | `/help/20240807/40912_1086360.html` |
| MuMuManager 命令行使用说明 | `/help/20240807/40912_1170006.html` |
| 如何连接 adb（端口规则） | `/help/20240807/40912_1073151.html` |
| ADB 远程调试 | `/help/20240902/40912_1178199.html` |
| 桥接模式连接 adb | `/help/20240807/40912_1164744.html` |
| 网络桥接教程与常见问题 | `/help/20240807/40912_1164754.html` |
| Android Studio 调试 | `/help/20240903/40912_1178625.html` |
| Magisk 安装 | `/help/20240807/40912_1136675.html` |
| Charles 抓包 | `/help/20240814/40912_1174291.html` |
| 修改 hosts | `/help/20260116/40912_1282142.html` |
| 脚本编辑器命令说明 | `/help/20260902/win-0003.html` |
| 开发者必备说明书（旧版 adb 汇总） | `/help/func/20190129/30131_797867.html` |
| UU 加速器导致 adb 不通 | `/help/20240807/40912_1144608.html` |

取不到：`/help/20240807/40912_1173300.html`（HttpCanary）已 404，本 skill 不写该流程。

## 五、抓文档的注意事项

- 站点是 **GBK**：Node 用 `new TextDecoder('gbk')`，PowerShell 用 `[Text.Encoding]::GetEncoding(936)`，否则中文全乱。
- 正文后面粘几百条「相关文章」，按 `文章已到底` 截断。
- 很多步骤只在图里（`nie.res.netease.com` 的 png/jpg），文字通常够用。
- 官方文档与实测冲突时，**以本文件实测为准**（root 开关、remount、中文输入三处已证伪文档）。

## 六、2026-12-16 复验：mumu.py 工具层与实机验证

环境：MuMu 6.8.8.0 / Android 15，实例 0（adb `127.0.0.1:16384`），app 在跑（`com.aspire.jiutian` 12580 debug 包）；`ffmpeg 9.1 essentials` 已装在 `F:\utils\ffmpeg\bin\`（`ffprobe.exe`、`ffplay.exe` 同目录）。

### 1. adb 选择（与旧文档冲突的修正）

- 本机 `ANDROID_HOME` / `ANDROID_SDK_ROOT` = `F:\agent-workbench\lingxi\Android\Sdk`，PATH 上的 `adb` 也是 SDK 的 `platform-tools\adb.exe`；版本与 MuMu 自带 adb 同为 `1.0.41`。
- 灵犀项目文档实测“MuMu 自带 adb 每条命令重拉 server、下一条 device not found”，项目统一用 SDK adb。`mumu.py` 的查找顺序：`--adb` / `MUMU_ADB` → `ANDROID_HOME` / `ANDROID_SDK_ROOT` 的 platform-tools → PATH → MuMu 自带。**不要在同一会话混用两个 adb 二进制**。

### 2. `scripts/mumu.py` 实测矩阵（全部通过）

| 子命令 | 实测结果 |
|---|---|
| `doctor` | 输出安装目录、manager 版本、选中的 adb、ffmpeg 路径版本、实例状态、前台 `com.aspire.jiutian/.ui.main.MainActivity`、`screen=1080x1920`、`/data` 剩余、`wm size` |
| `ensure` / `foreground` | 连接 16384 成功；前台 JSON 正常 |
| `shot` | `adb exec-out screencap -p` 直写 PNG，1080×1920，503 KB；解析 PNG 头宽高，无需 PIL |
| `ui` / `ui --json` / `ui --find` | `uiautomator dump /sdcard/window_dump.xml` + `cat`，输出 `文本 \| 中心 \| bounds \| flags \| 类型`；12580 首页/调试页节点完整（含 content-desc 按钮） |
| `tap-text` / `--dry-run` / `--index` | 点中「调试工具」(108,1727) 打开调试工具页；`--json` 支持 Content-desc 匹配 |
| `tap` / `swipe` / `key` | `tap 540 300` 取消防输入框焦点；`swipe 700 1100 250 1100` 滑动轮播；`key back` 关闭调试页/抽屉 |
| `type` | `你好 world 123` 正确输入到系统设置搜索框（中文+空格）；`%s` 字面量问题已用 keyevent 62 解决 |
| `launch` / `launch --activity` | monkey 正常；**坑**：该 debug 包含 LeakCanary 的 LAUNCHER Activity，`monkey -p com.aspire.jiutian` 可能进 `leakcanary.internal.activity.LeakLauncherActivity`，用 `--activity .ui.main.MainActivity`（`am start -n`）才稳定 |
| `wait-text` / `wait-stable` | 正常；切页后 `wait-text` 3~6s 命中；`wait-stable` 连续截图 MD5 判稳 |
| `logs` | `logcat -d -t N` 落盘，regex 过滤；本次过滤词 `flutter\|lingxi\|FATAL` 命中 0 行（正常） |
| `record --method window`（默认 auto） | **可用**：PrintWindow 抓 MuMu 渲染窗口 → ffmpeg rawvideo；**默认 30fps**；不置顶不抢焦点；最小化时自动移到副屏录制（`placed_on_secondary=true`）、结束还原最小化/原位；实测 3s → 98 帧 / 3.27s、`failed_frames=0`、视频 492×876、内容铺满 99%（当前 1920×1080@96dpi 副屏） |
| `record --method adb` | **不可用**：screenrecord 只有 1 帧（见上），仅保留给其它引擎；>170s 会分段 |
| `run scenario.json --out DIR` | 10 步遮挡场景 PASS（10fps 版本实测：`video.mp4` 283 帧 / 28.3s、4 PNG、`logcat.txt`、`result.md`；被顶置纯色窗口完全盖住时抽帧无覆盖色、18s 帧为调试工具页）；最小化+副屏 30fps 版复测：7 步精简场景 PASS、543 帧 / 18.1s、`failed_frames=0`、`placed_on_secondary=true`，结束后前台/窗口原位/最小化状态均保持 |

### 3. 录屏：PrintWindow 只抓 MuMu 窗口（2026-12-16 追测，取代 gdigrab 置顶方案）

- **最终方案**：对 `info` 里的 `render_wnd` 调 `PrintWindow(hwnd, hdc, PW_RENDERFULLCONTENT=2)`，`GetDIBits` 取 BGRA 帧，经 stdin 管道喂 `ffmpeg -f rawvideo -pix_fmt bgra` 编 H.264；后台线程按 **30fps** 取帧，落后时重复当前帧补齐时长，结束关闭 stdin 收尾。**不置顶、不抢焦点**，用户可在其它窗口继续工作。
- **性能实测（30fps 依据）**：747×1328 下 `PrintWindow` 单帧 12.1ms（≈82fps），`PrintWindow+GetDIBits` 12.1ms/帧；整条抓帧→管道→ffmpeg 编码流水 4.03s 写入 244 帧（≈60.5fps）→ 30fps 可稳定满足。输出尺寸 746×1328、时长准确；奇数宽高用 `scale=trunc(iw/2)*2:trunc(ih/2)*2` 修正；64 位下 GDI/Win32 句柄已设 ctypes `argtypes/restype`。
- **被遮挡实测**：起 `topmost` 品红 Tk 窗口完全盖住 MuMu 后 `run` 10 步场景 → 10/10 PASS（283 帧 / 28.3s），抽 1~27s 帧品红采样像素全为 0，18s 帧为调试工具页；遮挡下 `PrintWindow` 每帧照常更新（tap 后抓调试页、back 后抓首页）。
- **最小化 + 副屏实测**（当前显示器布局随环境变化，运行时动态读取）：主屏 `(0,0)-(2560,1440)` 144dpi，副屏 `(2560,0)-(4480,1080)` 96dpi。
  - 需启用 **Per-Monitor-V2 DPI 感知**（`SetProcessDpiAwarenessContext(-4)`）：否则系统 DPI 感知下跨屏坐标会被虚拟化（目标 2580 实际落到 3870），且 MuMu 在 96dpi 副屏上会出现内容只渲染在左上 2/3、其余黑块。启用后坐标正确，MuMu 跨 DPI 自适应缩放（757×1394→约 505×929，render 747×1328→约 495×880），等窗口/渲染区稳定 ~0.8s 后按最终尺寸抓帧，内容铺满（非黑区域占比 0.99）。
  - 恢复顺序：记下 `GetWindowPlacement` 正常矩形 → `ShowWindow(SW_SHOWNOACTIVATE=4)` → 立即 `SetWindowPos` 移到副屏（实测约 8ms 内离开主屏，不改变前台窗口）→ 等尺寸稳定。
  - 还原顺序：`SW_HIDE` 隐藏 → 隐藏状态下移回主屏原矩形并等稳定/必要时纠正 → `SW_MINIMIZE` 回最小化（主屏不出现可见窗口）。原窗口高度超出主屏工作区时会被 Windows 贴合（1394→1381，差 13px）。
  - `record --duration 3`（30fps）：`placed_on_secondary=true`、98 帧 / 3.27s、`failed_frames=0`、视频 492×876、内容铺满 0.99；结束后 `IsIconic=true`、窗口原位、前台窗口不变。
  - `run` 精简场景（30fps）：7/7 PASS、543 帧 / 18.1s、`failed_frames=0`、`placed_on_secondary=true`；结束后前台窗口不变、正常位置与渲染区尺寸保持最小化状态。
  - 单屏（无副屏）分支未单独实测。
- **为什么不用旧方案**：
  - `gdigrab -i desktop` 抓桌面合成画面，MuMu 被遮挡时会录到盖在上面的窗口，必须置顶+抢前台。
  - `gdigrab -i hwnd=...` 只抓到窗口外框标题栏，GPU 渲染区全黑；窗口可见时 `PrintWindow(flag=2)` 正常，flag=0 渲染区全黑。
  - 窗口最小化时直接 `PrintWindow` 返回 0 / 全黑，必须先无激活恢复。
  - `hide_window` 后窗口隐藏、`PrintWindow` 抓不到（0 像素），`show_window` 可恢复。
- **限制**：录制中改窗口大小/旋转/手动最小化/锁屏会让画面冻结或尺寸不匹配；`hide_window` 状态报错；不含系统音频（dshow 仅有 `麦克风 (Realtek(R) Audio)`，无立体声混音）；副屏 DPI/缩放与主屏不同时 MuMu 自适应缩小，录屏分辨率随之变低（当前副屏 96dpi 约 492×876，设备截图仍 1080×1920）。

### 4. App 行为观察（通用）

- `force-stop` 后冷启动 12580 debug 包：白屏约 15 秒才出首帧（`wait-stable`/`wait-text` 超时给 30~35s）；`uiautomator dump` 在白屏期间报 `null root node`，恢复后正常。
- App 内 `key back` 行为依赖页面：首页可能关抽屉/退出，调试页返回首页；每步后要用 `foreground` / `wait-text` 验证落在哪，不能假设。
- `record`/`run` 的 `launch` 用 `am start -n` 显式 Activity 时，若进程被系统杀掉会重新冷启动（白屏十几秒）；进程还在时只是把任务切回前台（约 1s）。

## 七、多实例车道与容量（2026-12-17）

- 多开：`MuMuManager create -v 1 -ver 15 -m` 新建 mini 盘实例 1（初始 0.094 GB；启动一次后约 0.26 GB）；实例 1 adb 端口 16416（16384+32），`mumu.py -v 1 doctor` 正常，初始 1920×1080 横屏。
- 两实例并发录屏：`mumu.py -v 0 record` 与 `-v 1 record` 同时各 3s 均成功（98 帧、`failed_frames=0`），互不干扰。
- 资源上限：本机 15.6 GB 内存、i7-13700H、RTX 4060 Laptop。两实例同时运行时可用物理内存仅 0.3~0.5 GB；单实例工作集约 0.9~1.5 GB、私有提交约 4.5 GB（默认 `performance_mem.custom=4`、4 核）。实例 1 首次 launch 在可用内存 0.3 GB 时 150s 未起来，缓解后约 40s 起来。**2 条车道是上限，不要开第 3 个**。
- 磁盘：实例 0 `data.vdi` 121.82 GB（非稀疏，按实际磁盘占用实测）；**不要 clone 实例 0**，新车道用 `create -v N -ver 15 -m`。
- 已知未实测：`scripts/mumu.py` 的 `lease` 车道租约/排队逻辑（status/acquire/renew/release、`run`/`record` 自动占道、FIFO、心跳、退出码 3、`-v` 必填）在加入当日因其他 agent 正在使用模拟器，**未在本机运行验证**；首次使用先 `lease status` 观察状态目录，再小步验证。
