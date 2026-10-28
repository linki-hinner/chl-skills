# 准备 profile 并启动假设备 Chrome

## 1. 复制浏览器 profile（保留登录态）

`--user-data-dir` 必须是**独立目录**，否则新参数会被已运行的 Chrome 吞掉。为了少登录一次，复制日常 profile：

```powershell
$src = "$env:LOCALAPPDATA\Google\Chrome\User Data"
$dst = 'C:\Users\office\AppData\Local\Temp\opencode\chrome_fake'
if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
New-Item -ItemType Directory -Path $dst | Out-Null
Copy-Item "$src\Local State" "$dst\Local State" -Force
robocopy "$src\Default" "$dst\Default" /E /XD "Cache" "Code Cache" "GPUCache" "DawnCache" "ShaderCache" "GrShaderCache" /NFL /NDL /NJH /NJS /NP | Out-Null
```

- `Local State` 必须在 user-data-dir 根目录，否则 cookie 解密与配置丢失
- 排除各类 Cache，体积从数百 MB 降到 ~80 MB
- Edge 同理：`$env:LOCALAPPDATA\Microsoft\Edge\User Data`，可执行文件 `msedge.exe`
- **日常 Chrome 正在运行时 `Cookies` / `Login Data` 常被锁**，复制失败但不报错，结果是登录态静默丢失。判断：比对 `$dst\Default\Cookies` 的体积；要稳妥就先让用户关掉日常 Chrome 再复制
- robocopy 加了 `/NJS` 后没输出是正常的，怀疑失败就用文件数 + 体积断言

## 2. 启动

```powershell
$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
            "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe") |
          Where-Object { Test-Path $_ } | Select-Object -First 1
$args = @(
  '--user-data-dir=C:\Users\office\AppData\Local\Temp\opencode\chrome_fake',
  '--use-fake-device-for-media-stream',
  '--use-file-for-fake-audio-capture=C:\Users\office\AppData\Local\Temp\opencode\mic_test.wav',
  '--use-fake-ui-for-media-stream',
  '--no-first-run','--no-default-browser-check',
  '--window-size=1440,900',
  'http://localhost:6007/miaoyi/web_external/simultaneous'
)
Start-Process -FilePath $chrome -ArgumentList $args
```

| 参数 | 作用 |
|---|---|
| `--use-fake-device-for-media-stream` | 摄像头 / 麦克风换成假设备 |
| `--use-file-for-fake-audio-capture=<abs path>` | WAV 作为麦克风输入；路径别带空格，或用引号包住 |
| `--use-fake-ui-for-media-stream` | 自动同意权限弹窗；**要测权限流程就去掉** |
| `--remote-debugging-port=9333` | 给 CDP 脚本用（见 `verify.md`） |
| `--ignore-certificate-errors` | 自签 / 内网 HTTPS 必需，否则页面白屏 |

## 3. 定位页面

管理系统一般有登录页与业务路由：

- 先查前端路由（如 `src/router/index.js`、`src/router/*.ts`）
- 或看浏览器 Sessions/History 里最近的 URL
- 直接进目标路由通常比从首页点进去快

## 4. 换音频 = 重启 Chrome

`--use-file-for-fake-audio-capture` 只在启动时解析；同一个 `--user-data-dir` 再启动不会生效，只会把参数交给旧实例。

```powershell
Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" |
  Where-Object { $_.CommandLine -like '*remote-debugging-port=9333*' -and $_.CommandLine -notlike '*--type=*' } |
  ForEach-Object { taskkill /PID $_.ProcessId /T /F }
```

## 5. 登录墙

远端 UAT 的短信/邮件码存在远端 Redis，本机拿不到，也无法自动点滑块/点选验证码。按成本排序：

1. 让用户在那个假设备窗口手动登录一次（profile 会记住，后续复用）
2. 本机后端：自己往本机 Redis 塞验证码再在 UI 里填（键规则 `<prefix>:<username>:<channel>`，web 渠道通常是 `0`）
3. 别手搓登录请求：前端会对用户名做 RSA、对验证码做 base64

## 6. 多开冲突

同一账号、同一房间双开可能互相顶号或串台。进房间前让用户退出旧窗口；纯本地离线页面一般无碍。
