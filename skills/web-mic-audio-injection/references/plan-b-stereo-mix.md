# 方案 B：立体声混音回环（备用）

仅在**必须使用用户当前浏览器实例**（登录态 / 会话无法复制）时使用。会外放声音，先用方案 A 或先问用户。

## 步骤

1. `Win+R` → `mmsys.cpl` → 录制 → 右键空白处 → 勾选“显示禁用的设备” → 启用“立体声混音”
2. 播放设备设为板载声卡（立体声混音抓的是本机混音流；蓝牙耳机旁路时抓不到）
3. 默认录音设备设为“立体声混音”（`IPolicyConfig::SetDefaultEndpoint`）
4. 循环播放 WAV，让用户点开录音

## IPolicyConfig 极简用法

PowerShell + `Add-Type` C#，CLSID `870AF99C-171D-4F9E-AF0D-E63DF40C2BC9`。

- 接口方法顺序必须完全一致（否则 vtable 错位，调用崩溃或静默失败）：
  GetMixFormat, GetDeviceFormat, ResetDeviceFormat, SetDeviceFormat,
  GetProcessingPeriod, SetProcessingPeriod, GetShareMode, SetShareMode,
  GetPropertyValue, SetPropertyValue, **SetDefaultEndpoint**, SetEndpointVisibility
- 设备 ID 格式：采集 `{0.0.1.00000000}.{guid}`，播放 `{0.0.0.00000000}.{guid}`
- role：`0=eConsole`、`1=eMultimedia`、`2=eCommunications`，三个都设一遍
- 返回值 0 不代表成功：必须用 `IMMDeviceEnumerator::GetDefaultAudioEndpoint` 回读确认
- 改完系统默认设备后，主动告知用户如何改回，或测试结束后恢复

## 前置检查

```powershell
# 设备状态：1=启用 2=禁用 4=未插入 ...（按需扩展）
Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture' |
  ForEach-Object {
    $name = (Get-ItemProperty "$($_.PSPath)\Properties" -ErrorAction SilentlyContinue).'{a45c254e-df1c-4efd-8020-67d146a850e0},2'
    $state = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).DeviceState
    "$name | state=$state"
  }
```

`DeviceState=2`（禁用）时 `SetDefaultEndpoint` 仍可能返回 S_OK 但不生效，必须先用 `IMMDeviceEnumerator` 枚举确认 `GetState`。
