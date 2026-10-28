# 验证链路真的通了

## 1. 证据层级

按可靠性排序，至少拿到两处：

1. **应用界面**：识别文字 / 译文字幕出现，且内容对应 WAV 里的句子
2. **后端日志**：ASR 请求、识别结果、消息推送
3. **数据库**：语音/识别记录表最后一条的时间与内容

只看到 `chrome processes: N` 或页面打开，不算验证。

## 2. 用 CDP 读写页面（免 Puppeteer）

加 `--remote-debugging-port=9333` 后，Node 18+ 自带 `fetch`/`WebSocket` 就够：

```javascript
// node cdp.js eval "<js>" | node cdp.js shot out.png | node cdp.js url
const fs = require('fs');
(async () => {
  const [cmd, arg] = process.argv.slice(2);
  const targets = await (await fetch('http://127.0.0.1:9333/json/list')).json();
  const page = targets.find(t => t.type === 'page' && t.url.includes('6007'))
            || targets.find(t => t.type === 'page');   // 必须过滤 type，否则会命中 browser_ui / omnibox 目标
  if (!page) throw new Error('no page target');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  };
  await new Promise(r => { ws.onopen = r; });
  const send = (method, params = {}) => new Promise(res => {
    const i = ++id; pending.set(i, res);
    ws.send(JSON.stringify({ id: i, method, params }));
  });
  if (cmd === 'eval') {
    const r = await send('Runtime.evaluate', { expression: arg, awaitPromise: true, returnByValue: true });
    fs.writeFileSync('cdp-out.json', JSON.stringify(r.result, null, 2), 'utf8');   // 让 Node 写 UTF-8
    console.log('saved cdp-out.json');
  } else if (cmd === 'shot') {
    const r = await send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(arg, Buffer.from(r.result.data, 'base64'));
  } else if (cmd === 'url') {
    console.log(page.url, page.title);
  }
  ws.close();
})().catch(e => { console.error(e); process.exit(1); });
```

常用表达式：

```javascript
document.body.innerText                         // 页面文字，用于断言字幕
location.href                                   // 当前路由，判断是否被踢回登录页
Object.keys(localStorage)                       // 登录态痕迹
[...document.querySelectorAll('button')].map(b => b.innerText.trim())
```

## 3. 编码坑

- **不要用 PowerShell 重定向接 Node 输出**（`node cdp.js eval ... > out.txt`）：会得到 UTF-16 / 混合编码的乱码
- 让脚本自己 `fs.writeFileSync(path, text, 'utf8')`，再用 Read 工具看
- PowerShell 管道里的 GBK 乱码同样不可信；需要落盘时用
  `[System.IO.File]::WriteAllLines($path, $lines, [System.Text.UTF8Encoding]::new($false))`
- `Runtime.evaluate` 返回 `{ result: { type, value } }`，取 `.result.value`

## 4. 归因：别把旧结果算到这次头上

- 很多应用**一进路由就自动开录**（或恢复上次会话）：打开窗口可能已经在跑上一份音频。先看 `location.href`、计时器、第一条字幕，确认是新会话
- 换音频后必须重启 Chrome，否则仍播旧文件
- 判断“词被删掉”还是“ASR 听错”：
  - 看译文：源文删词后译文会露出痕迹（如 `色情` 被删 → `Some people are spreading videos online`）
  - 看后端原始识别日志 / 入库的源文，那里通常是过滤前的原文
