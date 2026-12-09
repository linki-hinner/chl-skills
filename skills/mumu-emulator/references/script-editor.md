# MuMu 脚本编辑器命令语法

来源：官方 `https://mumu.163.com/help/20260902/win-0003.html`（MuMu 脚本编辑器命令说明）。用于 MuMu 内置的「脚本编辑器 / 宏 / 操作录制」——比堆 `adb shell input` 更适合写有分支和循环的自动化。

## 基本约定

- 命令与参数用**英文半角**
- 坐标原点在屏幕左上角，X 向右、Y 向下
- 时间单位**毫秒**（1000 = 1 秒）
- `方括号`表示可省略，输入时不要写方括号
- 文本与包名用**英文双引号**：`inputtext("hello")`
- `if / for / while / function / onkeyup` 是结构命令，**必须 `end` 收尾**
- `--` 开头是注释

## 命令索引

| 分类 | 命令 | 用途 |
|---|---|---|
| 触摸 | `tap(x,y)` | 点击 |
| 触摸 | `swipe(x1,y1,x2,y2[,time])` | 滑动（默认 100ms） |
| 触摸 | `touch(x,y,time)` | 长按 |
| 触摸 | `touchdown(x,y[,id])` | 按下不松（默认 id 0） |
| 触摸 | `touchmove(x,y[,id[,time]])` | 移动已按下触点（默认 100ms） |
| 触摸 | `touchup([id])` | 松开 |
| 触摸 | `movezoomin(x1,y1,x2,y2[,time])` | 双指放大（默认 50ms） |
| 触摸 | `movezoomout(x1,y1,x2,y2[,time])` | 双指缩小（默认 50ms） |
| 控制 | `delay(ms)` | 等待（编辑器留空默认 1000） |
| 控制 | `for i=1,n do ... end` | 循环 n 次 |
| 控制 | `while condition do ... end` | 条件循环 |
| 控制 | `if ... then ... [elseif ... then ...] [else ...] end` | 分支 |
| 控制 | `break` | 跳出循环（只能在循环内） |
| 控制 | `local name = value` | 变量 |
| 控制 | `function name() ... end` | 定义函数（先定义后调用，不能与命令重名） |
| 控制 | `name()` | 调用函数（面板名 `call`） |
| 控制 | `return [value]` | 函数返回（只能在函数内） |
| 控制 | `endscript()` | 立即停止整个脚本 |
| 设备 | `inputtext("text")` | 向当前焦点输入框输入文本 |
| 设备 | `enterstaring()` | 锁定并隐藏鼠标 |
| 设备 | `exitstaring()` | 解锁并显示鼠标 |
| 设备 | `getmouseposition()` | 取鼠标坐标到 `mousex` / `mousey` |
| 设备 | `isrunning("package")` | 应用是否在运行（返回真假） |
| 设备 | `setscreenscale(width,height[,scale])` | 按基准分辨率换算后续坐标 |
| 事件 | `onkeyup ... end` | 宏按键松开时执行（仅宏模式） |

## 细节

### 触摸

`touchdown` / `touchmove` / `touchup` 必须配对使用，且**触点 id 一致**；单独 `touchmove` 不构成完整触摸。

```lua
-- 按住 1 秒再松开
touchdown(500,300)
delay(1000)
touchup()

-- 拖动指定触点，500ms 内从 (300,500) 移到 (700,500)
touchdown(300,500,0)
touchmove(700,500,0,500)
touchup(0)

-- 双指外拉（放大）
touchdown(400,400,1)
touchdown(600,400,2)
touchmove(300,400,1,300)
touchmove(700,400,2,300)
touchup(1)
touchup(2)
```

### 控制

```lua
for i=1,5 do
  tap(500,300)
  delay(1000)
end

while isrunning("com.example.game") do
  tap(500,300)
  delay(1000)
end

if score > 100 then
  tap(500,300)
elseif score > 50 then
  tap(400,300)
else
  tap(300,300)
end

local waitTime = 1000
delay(waitTime)

function collectReward()
  tap(500,300)
  delay(1000)
end
collectReward()
```

### 设备

```lua
tap(500,300)
delay(300)
inputtext("hello")

getmouseposition()
tap(mousex,mousey)

if isrunning("com.example.game") then
  tap(500,300)
else
  endscript()
end

setscreenscale(1920,1080,1)   -- 之后坐标按 1920x1080 基准等比换算
tap(960,540)
```

### 宏事件

```lua
enterstaring()
touchdown(500,300)

onkeyup
  touchup()
  exitstaring()
end
```

## 常用组合

| 场景 | 写法 |
|---|---|
| 点击后等待 | `tap(500,300)` + `delay(1000)` + 下一步 |
| 重复点击 5 次 | `for i=1,5 do tap(500,300) delay(1000) end` |
| 只在应用运行时执行 | `if isrunning("com.xxx") then ... else endscript() end` |
| 输入文本 | `tap(500,300)` → `delay(300)` → `inputtext("hello")` |
| 长按读条 / 蓄力 | `touch(500,300,2000)` |
| 拖动视角 | `touchdown` → 多次 `touchmove` → `touchup` |

## 常见报错

| 提示 | 原因 | 处理 |
|---|---|---|
| 参数不完整 | 必填参数空着 | 补全 |
| 缺少结束语句 end | 结构没闭合 | 末尾加 `end` |
| 缺少对应的开头语句 | 多写了 `end` / `else` / `elseif` | 补开头或删多余 |
| 该命令需要放在循环内 | `break` 在循环外 | 移进 `for` / `while` |
| 该命令需要放在函数内 | `return` 在函数外 | 移进 `function` |
| 调用的函数不存在 | 函数没定义或名字错 | 先定义再调用 |
| 无意义代码 | 拼写 / 括号 / 参数格式不对 | 按索引核对 |

## 写脚本的纪律

- 每次界面变化后加 `delay`，别让下一条命令抢跑
- `touchdown` 与同 id 的 `touchup` 一定成对
- `while` 必须有明确退出条件（或内部 `break`）
- 函数先定义后调用，不要和内置命令重名
- 保存前清掉编辑器里的红色错误提示

## 和 adb 方案怎么选

| 需求 | 选择 |
|---|---|
| 固定流程、有分支/循环、要跟着游戏跑 | 脚本编辑器 |
| 从外部 CI / agent 触发、一次性的点击或装包 | `adb shell input` / `MuMuManager adb` |
| 需要读屏判断（OCR/找图） | adb 截图 + 外部识别，再回灌 `input tap` |
