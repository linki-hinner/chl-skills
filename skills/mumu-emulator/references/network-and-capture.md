# 网络：桥接 / 远程调试 / 抓包

> **实测范围**：本文件里只有「改 hosts 需要可写系统盘」和「adb 远程/桥接会用到的端口语义」经过本机验证；桥接开关、驱动安装/卸载、远程调试、Charles 与证书安装均**未在本机跑过**，步骤来自官方文档，首次使用时按现象微调。

## 一、网络桥接

用途：让实例像局域网内独立设备一样，与 PC、手机、其他实例互通（抓包、联调、同一网段访问）。

要求：模拟器 ≥ 3.9.2；需先装桥接驱动（未装时勾选不了）。

```powershell
# 用配置项开桥接（等价于 GUI：设备设置 → 网络 → 网络桥接模式）
& $mgr setting -v 0 -k net_bridge_open -val true
& $mgr setting -v 0 -k net_bridge_ip_mode -val dhcp        # 或静态
& $mgr setting -v 0 -k net_bridge_card -val "Intel(R) Ethernet Connection (2) I219-V"  # 选电脑正在用的网卡
# 静态模式再补：
#   net_bridge_ip_addr / net_bridge_gateway / net_bridge_subnet_mask / net_bridge_dns1 / net_bridge_dns2
& $mgr control -v 0 restart
```

驱动：GUI 里点「安装驱动」；命令行可用 `& $mgr driver install`（6.x）或旧版 `NetLwfInstall.exe`。

**卸载桥接驱动**：

```powershell
# 管理员 CMD
cd /d C:\Program Files\MuMuVMMVbox\Hypervisor
loadlwf.cmd -u                       # 提示 uninstalled successfully
driverquery /V | findstr "MuMuVMMNetLwf"   # 无输出=已卸干净
```

Windows 8 装驱动失败：管理员 CMD `Bcdedit.exe -set TESTSIGNING ON` → 重启 → 安装时选「始终安装此驱动程序软件」。

**桥接后 adb 连法**：`127.0.0.1:<端口>` 失效，改用 `adb devices` 里出现的 `IP:5555`（见 `adb.md` §1.3），或直接用 `& $mgr adb -v N -c "shell ..."`（不关心网络模式）。

## 二、ADB 远程调试（跨机）

设置中心 → 其他 → ADB 调试 →「开启本地和远程连接（不推荐）」（需 4.0.4.3263+），然后：

```powershell
& $adb connect 192.168.1.50:16384
```

端口仍是该实例的 adb 端口；用 `127.0.0.1` 连不到别的机器。

## 三、Charles 抓包（全流程）

### 3.1 模拟器侧准备

写 `/system` 只看磁盘模式（实测，root 开关不必要）：

```powershell
& $mgr setting -v 0 -k system_disk_readonly -val false
& $mgr control -v 0 restart
& $adb disconnect 127.0.0.1:16384 ; & $adb connect 127.0.0.1:16384   # 重启后旧连接 offline
```

> 装应用层证书（RE 管理器、指纹等）时才需要 `root_permission=true`。

### 3.2 Charles 侧

1. Proxy → Proxy Settings → Port `8888`
2. Proxy → SSL Proxying Settings → 勾 Enable → 加 `*:443`（host `*`，port `*`）
3. Help → SSL Proxying → Install Charles Root Certificate（装到 Windows 受信任根）
4. Help → Save Charles Certificate → 存 `Charles.pem`
5. Help → Local IP Address 记下本机 IP

### 3.3 虚拟网关重写（关键）

实例访问宿主机本地 API 时走虚拟网关 `10.0.2.2`，挂上 Charles 后必须改写：

- Tools → Rewrite → 勾 Enable Rewrite → Untitled Set → Add（Location）：protocol `http`，Host `10.0.2.2`
- 再 Add（Rule）：Type `Host`，Match Value `10.0.2.2`（勾 Match whole value），Replace Value `127.0.0.1`（Replace all），勾上该规则保存

> 若接口报错里的地址不是 `10.0.2.2`（虚拟网段会变），按实际地址同样 rewrite 到 `127.0.0.1`。

### 3.4 生成并安装证书（Android 系统级）

```powershell
# 在 Charles.pem 所在目录
openssl x509 -inform PEM -subject_hash_old -in charles.pem
# 输出首行如 d0c556f7 → 把 charles.pem 改名成 d0c556f7.0
```

没装 OpenSSL 就先装并把它 bin 目录加进系统 `Path`。

```powershell
& $adb kill-server
& $adb connect 127.0.0.1:<端口>
& $adb -s $dev root
& $adb connect 127.0.0.1:<端口>
& $adb -s $dev push d0c556f7.0 /system/etc/security/cacerts
& $adb -s $dev shell "chmod 664 /system/etc/security/cacerts/d0c556f7.0"
```

重启实例 → 重新 `adb root` → 抓包。

### 3.5 实例内设代理

设置 → 网络与互联网 → 互联网 → WiFi 右侧设置 → 编辑 → 高级选项 → 代理「手动」→ 主机名 = Charles 的 Local IP，端口 `8888`。

### 3.6 注意

- **多开实例、新装实例、覆盖安装实例都要各自装一遍证书**；已开可写系统盘 + root 的，直接跳到 3.4。
- 证书文件可复用（过期再生）。
- 只做应用层调试时，用 HttpCanary（实例内 App 抓包）更省事，官方也有独立教程页。

## 四、被代理/加速器掐断 adb

**UU 加速器（PC 端）**用了进程模式会导致 adb 连不上：

1. UU → 节点选择 → 模式改「路由模式」，取消勾选「进程模式」，保存并重启电脑
2. 还不行：任务管理器 → 详细信息 → 结束 adb 相关进程 → 重连
3. 改路由模式后连不上节点：UU 设置 → 自动修复 → 卸载虚拟网卡 → 重启 UU（可能还要重启电脑）

同理，Clash/其他 TUN 模式代理也会把 `127.0.0.1:<端口>` 之外的流量抢走；`NO_PROXY` 里加上 `127.0.0.1,localhost`。

## 五、其它相关工具

- CheatEngine 在 MuMu 上的用法：`https://mumu.163.com/help/20240807/40912_1171082.html`
- 桥接常见问题原文：`https://mumu.163.com/help/20240807/40912_1164754.html`
- 桥接下的 adb：`https://mumu.163.com/help/20240807/40912_1164744.html`
- Charles 原文：`https://mumu.163.com/help/20240814/40912_1174291.html`
