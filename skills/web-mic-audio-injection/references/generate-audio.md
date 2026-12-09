# 生成测试音频

Chrome 假设备只吃 **16 kHz / 单声道 / 16-bit PCM WAV**，其它格式会直接静音（不是报错）。

## 1. 普通多句

```powershell
Add-Type -AssemblyName System.Speech
$sp = New-Object System.Speech.Synthesis.SpeechSynthesizer
$sp.GetInstalledVoices() | ForEach-Object { "$($_.VoiceInfo.Name) | $($_.VoiceInfo.Culture)" }
$sp.SelectVoice('Microsoft Huihui Desktop')   # 中文；纯英文环境用 Microsoft Zira Desktop
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
  16000,
  [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
  [System.Speech.AudioFormat.AudioChannel]::Mono)
$wav = 'C:\Users\office\AppData\Local\Temp\opencode\mic_test.wav'
$sp.SetOutputToWaveFile($wav, $format)
$sp.Speak("大家好。现在我们开始今天的会议。今天主要讨论三个议题。第一，项目进度情况。第二，人力资源安排。第三，下一步的工作计划。")
$sp.Dispose()
```

## 2. 需要句间停顿时用 SSML

一次写文件、一次合成，比分多次 `Speak()` 好控制：

```powershell
$ssml = @'
<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="zh-CN"><voice name="Microsoft Huihui Desktop"><prosody rate="0" volume="100">
第一句。<break time="1200ms"/>
第二句。<break time="1200ms"/>
第三句。
</prosody></voice></speak>
'@
Add-Type -AssemblyName System.Speech
$sp = New-Object System.Speech.Synthesis.SpeechSynthesizer
$sp.SelectVoice('Microsoft Huihui Desktop')
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
  16000,
  [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
  [System.Speech.AudioFormat.AudioChannel]::Mono)
$sp.SetOutputToWaveFile('C:\Users\office\AppData\Local\Temp\opencode\mic_test.wav', $fmt)
$sp.SpeakSsml($ssml)
$sp.Dispose()
```

## 要点

- 多句、带标点，才能覆盖分段识别与断句逻辑；Chrome 会**循环播放**该文件，不必做很长
- 时长估算：16 kHz / 单声道 / 16-bit = 32000 B/s，`秒数 ≈ 字节数 / 32000`。14 句 + 1.2 s 停顿约 3.5 分钟，长音频要预留等待，别反复重启打断
- 台词要选 **ASR 一定听得对**的词：人名、书名、生僻组合被听错时会和你要验证的逻辑混在一起（实例：`共和制度` 被识别成 `和制度`，差点误判成敏感词被删）
- 要测"某句被丢掉"，宁可写得自然一些，不要为了塞词把句子造得不像人话
- PowerShell 5.1 下中文可能乱码，确认内容用 `[System.IO.File]::ReadAllText($wav...)` 不靠谱，直接看识别结果更实际
