# 坑位清单

## 音频与设备

- **格式别猜**：16 kHz / 单声道 / 16-bit PCM 最稳。采样率不对时前端 AudioWorklet 会重采样，但假设备文件本身格式不对会直接**静音**（无报错）
- **Chrome 循环播放文件**：不必造很长；但文件播完后不会自动停会话，录音可能一直在跑
- **换音频必须重启 Chrome**：`--use-file-for-fake-audio-capture` 只在启动时解析；同 profile 再启动只会把参数交给旧实例
- **前端常无设备选择**：多数页面直接 `getUserMedia({audio: ...})` 用系统默认设备，先 `grep getUserMedia` 确认，再决定要不要动系统设备

## 权限与安全上下文

- `getUserMedia` 需要安全上下文：`localhost` / `127.0.0.1` 可用 http；局域网 IP 必须 https，否则 `navigator.mediaDevices` 为 `undefined`
- 自签 / 内网证书会导致页面白屏：加 `--ignore-certificate-errors`
- 命令行探测别用裸 `curl`：`curl -k`；不加 `-k` 时返回 `000` 只代表证书校验失败

## 登录态

- 日常 Chrome 在跑时复制 profile，`Cookies` / `Login Data` 常被锁：复制失败且无提示 → 登录态静默丢失。比对 `Default\Cookies` 体积可判断
- 验证码（短信/邮件/点选滑块）基本无法自动化：远端码在远端 Redis。让用户在新窗口登录一次最省时间
- 本机后端可自己往 Redis 塞码，键规则 `<prefix>:<username>:<channel>`（web 渠道通常 `0`）；但前端对用户名做 RSA、验证码做 base64，别手搓请求
- 复制 profile、重启 Chrome 都在同一个目录上进行，登录一次后可以反复复用

## 运行与归因

- **同账号双开冲突**：同一房间双开可能互相顶号 / 串台，进房前让用户退出旧窗口
- **页面自动开录**：进路由即 `startRecording` 的应用，窗口一开就在跑旧会话；先确认是新会话再下结论
- **别用"进程存在"当验证**：界面内容 / 后端日志 / 数据库才是证据
- **ASR 听错 ≠ 业务删词**：人名、书名、生僻词容易被听成别的字。用译文和原始识别日志交叉验证
- **长音频耐心等**：14 句带停顿约 3.5 分钟，中途重启会前功尽弃

## 编码与工具

- PowerShell 5.1 控制台是 GBK：中文乱码不可信，结果落 UTF-8 文件再看
- 不要让 PowerShell 重定向接 Node 输出（UTF-16 乱码），交给脚本自己写文件
- `/json/list` 里有 `browser_ui`、`omnibox` 等非页面目标，选 target 时务必过滤 `type === 'page'`

## 方案 B 专属

- **Stereo Mix 常常是禁用状态**：`MMDevices\Audio\Capture\<guid>\DeviceState` 里 2=禁用、1=启用
- 禁用时 `IPolicyConfig::SetDefaultEndpoint` 会**返回 0（S_OK）但不生效**，必须用 `IMMDeviceEnumerator::GetDefaultAudioEndpoint` 回读确认
- `HKLM\...\MMDevices` 受保护，UAC 提权也可能 Access Denied，别在这上面耗时间，回方案 A
- 会外放给周围人：先问用户，或先静音扬声器（Stereo Mix 通常抓混音前的流）
