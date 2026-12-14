# Cookie 导出扩展

在 Edge 或 Chrome 中加载本目录（`extensions/cookie-export`）后，可一键导出本地下载工具需要的 Cookie 文件（含 HttpOnly）。

## 安装

1. 浏览器打开 `edge://extensions/`（Chrome 为 `chrome://extensions/`）。
2. 开启「开发人员模式」。
3. 点击「加载解压缩的扩展」，选择本目录。
4. 打开并登录对应网站，点击工具栏中的扩展图标，按平台导出。

## 导出文件

| 平台 | 文件名 |
|---|---|
| 抖音 | `douyin_cookies.txt` |
| 小红书 | `xhs_cookies.txt` |
| B站 | `bilibili_cookies.txt` |
| YouTube | `youtube_cookies.txt` |
| X | `twitter_cookies.txt` |
| Instagram | `instagram_cookies.txt` |

将导出的文件放到下载工具同目录（或项目的根目录）。Cookie 通常几周后过期，重新导出覆盖即可。更新扩展文件后，请回到扩展管理页点一次「重新加载」。
