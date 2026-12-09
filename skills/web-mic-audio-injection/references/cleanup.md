# 清理

测试结束后按顺序收尾，别留下假设备实例和占端口的前端进程。

```powershell
# 1) 只杀假设备实例：按调试端口过滤，且排除渲染子进程
Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" |
  Where-Object { $_.CommandLine -like '*remote-debugging-port=9333*' -and $_.CommandLine -notlike '*--type=*' } |
  ForEach-Object { taskkill /PID $_.ProcessId /T /F }

# 2) 本次自己起的 dev server 也收掉，并确认端口释放
Get-CimInstance Win32_Process -Filter "Name='node.exe'" |
  Where-Object { $_.CommandLine -like '*<前端仓库名>*' } |
  ForEach-Object { taskkill /PID $_.ProcessId /T /F }
curl.exe -s -o NUL -w "%{http_code}" http://localhost:6007/    # 期望 000

# 3) 只删本次生成的文件
Remove-Item 'C:\Users\office\AppData\Local\Temp\opencode\chrome_fake' -Recurse -Force
Remove-Item 'C:\Users\office\AppData\Local\Temp\opencode\mic_test.wav' -Force
```

注意：

- 临时目录常被多个任务共用，**别整目录递归删除**，只删 profile、wav、ssml、截图、日志、临时脚本
- Chromium 杀主进程用 `taskkill /T` 才连根清理；`Stop-Process` 只停单个进程
- 用户自己的后端 / 数据库 / 中间件不要动，除非任务明确要求
