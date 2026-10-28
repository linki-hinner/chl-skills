---
name: web-mic-audio-injection
description: 给浏览器里的 Web 应用注入“假麦克风”音频，用于不方便说话时的语音链路测试（ASR/同传/录音上传）。当用户说“不方便说话但想测语音”“帮我传一段音频进去”“模拟麦克风输入”“没有虚拟声卡”，或需要端到端验证麦克风采集→后端识别链路时使用。Windows + Chrome，不装驱动、不出声、不改系统默认设备。
---

# web-mic-audio-injection

用 Chrome 的假音频设备把一段预生成 WAV 当作麦克风输入，走真实的 `getUserMedia` → AudioWorklet → WebSocket/HTTP 链路，验证语音识别、同传、录音上传。

## 何时使用

- 不方便说话但要测语音识别 / 同传 / 录音上传
- 需要可重复的固定输入（回归、长音频、多语种）
- 不想装虚拟声卡（VB-Cable、VoiceMeeter），也不想改系统默认设备

**不适用**：麦克风权限弹窗、设备选择 UI（假设备会绕过这些交互）、真实声学与降噪效果。

## 方案选择

| 方案 | 出声 | 需要管理员 | 需要装东西 | 适用 |
|---|---|---|---|---|
| **A. Chrome 假音频设备**（首选） | 否 | 否 | 否 | 绝大多数情况 |
| B. 立体声混音回环 | 是 | 通常需要 | 否 | 必须用用户当前浏览器实例 |
| C. 虚拟声卡 | 否 | 需要 | 需要 | 必须精确控制设备名 / 多路混音 |

默认走 A。只有登录态无法复制、必须用用户当前实例时才考虑 B（`references/plan-b-stereo-mix.md`）。

## 方案 A：五步

1. **生成音频** —— 16 kHz / 单声道 / 16-bit PCM WAV，Windows TTS 或 SSML。见 `references/generate-audio.md`
2. **准备 profile** —— 复制日常 Chrome 的 user-data-dir 到独立目录，否则新参数会被已运行实例吞掉。见 `references/launch-chrome.md`
3. **启动** —— `--use-fake-device-for-media-stream` + `--use-file-for-fake-audio-capture=<wav>` + `--use-fake-ui-for-media-stream`，需要脚本驱动时加 `--remote-debugging-port=9333`。见同上
4. **验证** —— 界面字幕 / 后端日志 / 数据库，至少两处对得上，别只看进程是否存活。见 `references/verify.md`
5. **清理** —— 按调试端口杀掉假设备实例、收掉自己起的 dev server、只删本次临时文件。见 `references/cleanup.md`

## 最容易踩的六条

1. 换音频必须重启 Chrome：`--use-file-for-fake-audio-capture` 只在启动时解析，同 profile 再启动只会交给旧实例。
2. 日常 Chrome 在跑时复制 profile，`Cookies` 常被锁且无报错 → 登录态静默丢失。
3. 局域网 / 自签 HTTPS 要加 `--ignore-certificate-errors`；探测用 `curl -k`，不加 `-k` 返回 000 不代表服务没起。
4. 短信/邮件验证码拿不到时，让用户在那个窗口手动登录一次，profile 会记住。
5. 页面可能一进路由就自动开始录音，先确认是新会话再归因结果。
6. 验证“过滤 / 改写”类逻辑时译文是最好的探针，比肉眼对源文更可靠，也能区分删词与 ASR 听错。

完整清单：`references/pitfalls.md`。
