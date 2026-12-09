# MuMuManager CLI 全量参考

工具位置：`<安装目录>\nx_main\MuMuManager.exe`（老版本为 `<安装目录>\shell\MuMuManager.exe`）。同目录 `mumu-cli.exe` 功能一致。官方要求模拟器 ≥ 4.0.0.3179；本机实测 6.8.8.0 已扩展出官方文档未列的子命令（`upgrade` / `simulation` / `sort` / `driver` / `log` / `sh` / `main`）。

所有命令返回 JSON（stdout），便于 `ConvertFrom-Json` / `jq`。`& $mgr <cmd> -h` 是最权威的帮助，版本升级后先看它。

## 通用参数

- `-v, --vmindex <vmindex>`：实例索引。三种写法：`-v 1`、`-v 3,5,6`、`-v all`
- `-ver, --version <android_version>`：Android 引擎版本 `auto|12|15`（6.x 起支持双引擎）
- 实例索引 = 多开器里的序号，不是窗口标题；索引可复用于所有子命令

## 子命令总览

| 子命令 | 作用 |
|---|---|
| `version` | 打印管理器/模拟器版本 `{"version":"6.8.8.0"}` |
| `info` | 查实例信息（端口、状态、磁盘…） |
| `create` | 新建实例（`-n` 批量、`-v` 指定索引、`-m` mini 磁盘、`-ver` 引擎版本） |
| `clone` / `copy` | 复制实例 |
| `upgrade` | 升级实例的 Android 引擎（`--status` 查进度、`--cancel` 取消下载、`--no-keep` 不保数据） |
| `delete` | 删除实例（`--no_wait` 不等待） |
| `rename` | 改名（`-n`） |
| `import` | 导入 `.mumudata`（`-p` 可多个、`-n` 次数） |
| `export` | 导出 `.mumudata`（`-d` 目录、`-n` 名、`-z` 压缩） |
| `control` | 启停/窗口/应用/工具栏/快捷方式 |
| `setting` | 读改实例配置（也可读改全局默认值） |
| `adb` | 转发 adb 命令 |
| `sh` | 直接跑实例 shell（比 `adb -c "shell ..."` 更省事） |
| `simulation` | 改机：`android_id` / `mac_address` / `imei` |
| `sort` | 按网格重排所有实例窗口 |
| `driver` | 装/卸驱动（桥接等） |
| `log` | 管理器日志开/关 |
| `main` | 控制主程序：`launch` / `close` / `kill` / `engine` |

## info 输出字段

**两种返回结构（实测，最容易踩的坑）**：

- `info -v 0` → **扁平对象**，字段直接在顶层：`{"adb_port": 16384, "index": "0", ...}`
- `info -v all` → **按索引的 map**：`{"0": {...}, "1": {...}}`

```powershell
(& $mgr info -v 0 | ConvertFrom-Json).adb_port          # 单实例
(& $mgr info -v all | ConvertFrom-Json).'0'.adb_port    # 全部
```

实例**未启动**时（本机实测）：

```json
{
  "0": {
    "android_version": "15.0",
    "created_timestamp": 1795591252260651,
    "disk_size_bytes": 254067890,
    "error_code": 0,
    "hyperv_enabled": true,
    "index": "0",
    "info_source": "rpc",
    "is_android_started": false,
    "is_main": false,
    "is_process_started": false,
    "name": "MuMu安卓设备"
  }
}
```

实例**已启动**时追加（官方字段说明）：

| 字段 | 含义 |
|---|---|
| `adb_host_ip` / `adb_port` | adb 地址与端口，**只有启动后才有** |
| `pid` / `headless_pid` | 外壳进程 / 虚拟机进程 PID |
| `main_wnd` / `render_wnd` | 主窗口 / 渲染窗口句柄（十六进制字符串） |
| `player_state` | 外壳启动阶段（如 `starting_rom`） |
| `launch_time` | 运行时长（毫秒） |
| `launch_err_code` / `launch_err_msg` | 启动错误码与描述 |
| `vt_enabled` | 是否开了 VT |
| `is_android_started` | 安卓系统是否起来（true 才能 adb） |
| `is_process_started` | 进程是否在 |

`error_code != 0` 表示查询本身失败；`android_version` / `info_source` 是新版本新增字段，老文档没有。

`launch` 后字段陆续出现（实测时间线）：约 15s 出现 `adb_host_ip` / `adb_port` / `pid` / `main_wnd` / `player_state`，约 30s（第二实例）/ 220s（首次冷启）`is_android_started` 才变 `true` 且 `player_state` 为 `start_finished`。

## 返回值形态

| 子命令 | 返回 |
|---|---|
| `info` / `setting` / `app info` / `simulation` | 数据 JSON（扁平或 map，见上） |
| `control` / `sort` / `delete` / `restart` 等动作类 | `{"errcode":0,"errmsg":""}` |
| `create` | 按新索引返回 map：`{"1":{"errcode":0,"errmsg":""}}` |

动作类**只看 `errcode`**；`launch` 返回 0 不代表安卓已经起来，要再查 `is_android_started`。

## control 子命令

```powershell
# 生命周期
& $mgr control -v 0 launch                       # 启动
& $mgr control -v 0 launch -pkg com.xxx          # 启动并拉起应用（-pkg 是 launch 的参数）
& $mgr control -v 0 shutdown                     # 关闭
& $mgr control -v 0 restart                      # 重启

# 窗口
& $mgr control -v 0 show_window
& $mgr control -v 0 hide_window                  # 后台跑，不占屏幕
& $mgr control -v 0 layout_window -px 100 -py 100 -sw 1600 -sh 900
#   -px/-py 以屏幕左上角为原点，-sw/-sh 宽高；只给部分参数则只改那部分

# 应用
& $mgr control -v 0 app install   -apk C:\test.apk      # 支持 apk / xapk / apks
& $mgr control -v 0 app uninstall -pkg com.xxx
& $mgr control -v 0 app launch    -pkg com.xxx
& $mgr control -v 0 app close     -pkg com.xxx
& $mgr control -v 0 app info      -pkg com.xxx          # {"state":"running|stopped|not_installed"}
& $mgr control -v 0 app info -i                         # 已安装列表 + 当前激活应用
```

`app info -i` 返回形如 `{"active":"com.mumu.launcher","com.netease.onmyoji":{"app_name":"阴阳师","version":"1.7.69","version_code":"..."}}`（实测含系统应用，字段多了 `version_code`）。

### tool（工具栏能力）

```powershell
& $mgr control -v 0 tool func -n rotate         # 屏幕旋转
& $mgr control -v 0 tool func -n go_home        # 主页
& $mgr control -v 0 tool func -n go_back        # 返回
& $mgr control -v 0 tool func -n top_most       # 窗口置顶
& $mgr control -v 0 tool func -n fullscreen     # 全屏
& $mgr control -v 0 tool func -n shake          # 摇一摇
& $mgr control -v 0 tool func -n screenshot     # 模拟器自带截屏
& $mgr control -v 0 tool func -n volume_up / volume_down / volume_mute
& $mgr control -v 0 tool cmd  -c "svc wifi enable"   # 断/连网也是这条
& $mgr control -v 0 tool cmd  -c "svc wifi disable"

& $mgr control -v 0 tool downcpu -c 50          # 限 CPU 1~100
& $mgr control -v 0 tool location -lon 114.1 -lat -23   # 虚拟定位
& $mgr control -v 0 tool gyro -gx 40 -gy 20 -gz 30      # 重力感应（单位：度）
```

实测细节：

- `tool func -n rotate` 会把显示 override 在 `1920x1080` ↔ `1080x1920` 之间切换（`wm size` 的 `Physical size` 不变），脚本里旋转后必须重新读截图尺寸。
- `tool func -n screenshot` 存到 `C:\Users\<用户>\Documents\MuMu共享文件夹\Screenshots\MuMu-YYYYMMDD-HHmmss-SSS.png`，返回 `{"errcode":0,"errmsg":""}`。
- `tool func -n go_home` / `go_back` 与 `adb -c go_home` 等效（实测前台回到 launcher）。

### shortcut（桌面快捷方式）

```powershell
& $mgr control -v 0 shortcut create -n test -i C:\test.ico -pkg com.xxx
& $mgr control -v 0 shortcut delete
```

## setting（配置读写）

```powershell
& $mgr setting -v 0 -a                 # 全部配置
& $mgr setting -v 0 -aw                # 全部可写配置
& $mgr setting -v 0 -i                 # 每个 key 的元信息（实测返回 desc/readable/writable；文档提到的“可选值”本版本没有）
& $mgr setting -v 0 -k root_permission -i
& $mgr setting -v 0 -k max_frame_rate                 # 读
& $mgr setting -v 0 -k max_frame_rate -val 120        # 写
& $mgr setting -v 0 -k a -val 1 -k b -val 2           # 多键同改
& $mgr setting -v 0 -k phone_number -val __null__     # 清空用 __null__
& $mgr setting -v 0 -p C:\conf.json                   # 按 JSON 批量改（UTF-8；与 -k/-val 互斥）
& $mgr setting -a                                   # 全局默认值：读全部
& $mgr setting -k max_frame_rate                   # 全局默认值：读
& $mgr setting -k max_frame_rate -val 120          # 全局默认值：写（新建实例生效）
```

值统一是**字符串**（`"true"` 不是 `true`）。改完基本都要 `control restart` 生效。

### 可写配置项（本机 6.8.8.0 实测 44 项）

| key | 含义 | 本机默认 |
|---|---|---|
| `apk_asscciation` | 关联 APK 文件（原文拼写就是 asscciation） | `true` |
| `app_keptlive` | 后台挂机保活 | `false` |
| `dynamic_adjust_frame_rate` | 动态调整帧率 | `false` |
| `dynamic_low_frame_rate_limit` | 动态降帧下限 | `15` |
| `force_discrete_graphics` | 强制独显 | `true` |
| `gpu_mode` | GPU 型号档位 | `middle` |
| `gpu_model.custom` | 自定义 GPU 型号 | `Adreno (TM) 640` |
| `joystick_auto_connect` | 手柄自动连接 | `true` |
| `max_frame_rate` | 最高帧率上限（30/60/120/240 视版本） | `60` |
| `mini_disk` | mini 磁盘模式 | `false` |
| `mouse_style` | 模拟器定制鼠标指针 | `true` |
| `net_bridge_card` | 桥接网卡名 | 空 |
| `net_bridge_dns1` | 桥接 DNS1 | 空 |
| `net_bridge_dns2` | 桥接 DNS2 | 空 |
| `net_bridge_gateway` | 桥接网关 | 空 |
| `net_bridge_ip_addr` | 桥接静态 IP | 空 |
| `net_bridge_ip_mode` | `dhcp` / 静态 | `dhcp` |
| `net_bridge_open` | 是否开桥接 | `false` |
| `net_bridge_subnet_mask` | 桥接掩码 | 空 |
| `performance_cpu.custom` | 自定义 CPU 核数 | `4` |
| `performance_mem.custom` | 自定义内存 GB | `4.000000` |
| `performance_mode` | 性能档位 `low/middle/high` | `middle` |
| `phone_brand` | 机型品牌 | `vivo` |
| `phone_imei` | IMEI | 本机实例自带值 |
| `phone_miit` | 入网型号 | `V2364A` |
| `phone_model` | 手机型号 | `S19` |
| `phone_number` | 手机号 | 空 |
| `player_name` | 实例名 | `MuMu安卓设备` |
| `quit_confirm` | 退出确认弹窗 | `true` |
| `renderer_mode` | 渲染模式 `vk` / `dx` / `gl` | `vk` |
| `renderer_strategy` | 显存策略 `auto` | `auto` |
| `resolution_dpi.custom` | 自定义 DPI | `280.000000` |
| `resolution_height.custom` | 自定义高 | `1080.000000` |
| `resolution_mode` | 分辨率模式（如 `tablet.1`） | `tablet.1` |
| `resolution_width.custom` | 自定义宽 | `1920.000000` |
| `root_permission` | ROOT 权限 | `false` |
| `screen_brightness` | 画面亮度 | `50` |
| `show_frame_rate` | 显示帧率 | `false` |
| `system_disk_readonly` | 只读系统盘（改 hosts/证书前要置 false） | `true` |
| `system_volume_close` | 关闭系统声音 | `false` |
| `vertical_sync` | 垂直同步 | `false` |
| `window_auto_rotate` | 自动旋转 | `true` |
| `window_save_rect` | 记住窗口位置大小 | `true` |
| `window_size_fixed` | 固定窗口尺寸不可拉伸 | `false` |
| `prevent_sleep` | 阻止电脑休眠（官方文档列有；本机 6.8.8.0 `-aw` 未出现，按版本而定） | — |

键集合随版本变化，**写之前先 `setting -aw` 或 `setting -k <key> -i` 确认**。

## adb 转发

```powershell
& $mgr adb -v 0 -c connect          # 等价 adb connect <host>:<port>
& $mgr adb -v 0 -c disconnect
& $mgr adb -v 0 -c root             # 提权（需先开 root_permission）
& $mgr adb -v 0 -c "shell pm list package | grep onmyoji"
& $mgr adb -v 0 -c "shell input swipe 100 500 100 200 300"
& $mgr adb -v 0 -c input_text 中文文本
```

内置 keyevent 别名（实测自 6.8.8.0 帮助）：

| 别名 | keyevent |
|---|---|
| `go_back` | 4 |
| `go_home` | 3 |
| `go_task` | 187 |
| `key_delete` | 67 |
| `key_enter` | 66 |
| `key_space` | 62 |
| `volume_up` | 25 |
| `volume_down` | 24 |
| `volume_mute` | 164 |

## sh（新版本）

```powershell
& $mgr sh -v 0 -c "getprop ro.product.model"
& $mgr sh -v 0 -c "pm list packages -3"
& $mgr sh -v 0 -c go_home
```

## simulation（改机）

```powershell
& $mgr simulation -v 0 -sk imei -sv 869123456789012
& $mgr simulation -v 0 -sk android_id -sv <hex>
& $mgr simulation -v 0 -sk mac_address -sv <mac>
& $mgr simulation -v 0 -sk imei -sv __null__      # 清空恢复随机
& $mgr simulation -v 0 -sk imei                   # 只读：返回 {"imei":""}（空=未覆盖）
```

## 批量与生命周期套路

```powershell
# 建 3 个 Android 15 实例，全部启动并隐藏窗口，装同一个包
& $mgr create -n 3 -ver 15
& $mgr control -v all launch
& $mgr control -v all hide_window
& $mgr control -v all app install -apk C:\game.apk

# 克隆主实例做一组隔离环境
& $mgr clone -v 0 -n 5
& $mgr rename -v 1,2,3,4,5 -n worker

# 备份/迁机
& $mgr export -v 0 -d D:\backup -n base --zip
& $mgr import -p D:\backup\base.zip -n 2

# 收尾
& $mgr control -v all shutdown
& $mgr delete -v 5,6,7
```

实测节奏（本机 6.8.8.0）：`create` 约 1s 返回；`control launch` 返回 `errcode 0` 后**必须轮询** `is_android_started`（第二实例约 30s，首次冷启动约 220s，`restart` 约 18~22s）。批量启动后逐个等状态，否则 `adb connect` 会连到 `offline`。

## 排错

- 命令无输出 / `error_code` 非 0：主程序没起，先 `& $mgr main launch`
- `control launch` 后 `is_android_started` 一直 false：看 `launch_err_code` / `launch_err_msg`；常见是 VT 未开、Hyper-V 冲突、磁盘不足。**首次冷启动可能 220s**，别 60s 就判失败
- 取不到 `adb_port`：先确认 `is_android_started` 为 true（端口约 15s 后才出现）
- adb 连上但 `device offline`：实例刚重启，`disconnect` + `connect` 重连（见 `adb.md`）
- 解析出来是空：`info -v N` 是扁平结构、`info -v all` 才是 map，别混用
- 批量启动很吃内存：先 `tool downcpu` 限 CPU，`performance_mem.custom` 别给太大
- `setting` 写完没效果：忘了 restart；或写到了全局（漏 `-v`）
