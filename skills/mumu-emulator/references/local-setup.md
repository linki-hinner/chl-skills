# 本机实测记录（2026-11-26，MuMu 6.8.8.0 / Android 15 引擎）

本文件是 `mumu-emulator` 的实验台账：哪些是在这机器上真跑出来的，哪些还是官方文档转述。版本升级或换机器后请重跑一遍关键项。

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
| 管理器 / adb | `nx_main\MuMuManager.exe`、`nx_main\mumu-cli.exe`（同版本）、`nx_main\adb.exe` |
| 管理器版本 | `{"version": "6.8.8.0"}` |
| 主程序（nx_main） | 1.8.8.5891 |
| 安卓引擎 | `mumu15` → Android 15.0，引擎 15.8.8.5893，目录 `nx_device\15.0\` |
| 自带 adb | 1.0.41 / 36.0.0-13206524 |
| 实例虚拟机目录 | `vms\MuMuPlayer-15.0-0`（命名 `MuMuPlayer-<android>-<index>`） |
| 共享文件夹 | `C:\Users\<用户名>\Documents\MuMu共享文件夹`（内含 `Screenshots\`） |
| 桥接驱动目录 | `C:\Program Files\MuMuVMMVbox\Hypervisor` |
| 虚拟硬件 | V2364A / vivo / Android 15 / x86_64 / Adreno 640 / GLES 3.2 |
| 默认显示 | `tablet.1`，override `1920x1080` @280dpi（`wm size` 报 base 1080x1920） |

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
| `screencap -p` | PNG **1920×1080**，约 1.86 MB |
| `screenrecord --time-limit 10` | 到点自停，5s 静态画面约 30 KB |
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
