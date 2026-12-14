# 常见问题

## 安装与信任

### 下载的 exe 安全吗？为什么 Windows 会拦？

Windows 安装包目前没有商业代码签名证书，所以 SmartScreen 可能显示「已保护你的电脑」。这只表示系统不认识发布者，不等于检测到病毒。请只从本仓库的 Releases 页面下载，并用附件中的 `SHA256SUMS.txt` 校验：

```powershell
Get-FileHash .\multiplatform-downloader.exe -Algorithm SHA256
```

把输出与 Release 的 `SHA256SUMS.txt` 对照。若组织的安全策略禁止运行未签名程序，请从源码运行，不要关闭杀毒软件。项目不收集遥测，详见 [隐私说明](../PRIVACY.md)。

### 启动为什么比较慢？

单文件 exe 每次启动都要解压 Python、yt-dlp、curl_cffi、ffmpeg 等运行库，并接受安全软件扫描，通常需要几秒到几十秒。启动期间不要反复双击。

### 怎么安装 Cookie 导出扩展？

打开程序 → 点「引导」→「安装扩展（复制并打开目录）」→ 在 Edge 打开 `edge://extensions/`（Chrome 是 `chrome://extensions/`）→ 开启「开发人员模式」→「加载解压缩的扩展」→ 选择刚打开的 `cookie-export` 文件夹。

加载后打开对应网站并保持登录，点扩展图标导出。把下载的 txt 放到 exe 旁边（源码运行时放项目根目录或程序目录），首次检测需要重启程序。扩展只申请 Cookie 和下载权限，不上传数据，代码在 [extensions/cookie-export](../extensions/cookie-export)。

### Cookie 多久过期？

通常几周，也可能更短。抖音解析失败、小红书跳到登录页、B站突然只剩 1080P 等，先重新导出对应 Cookie 覆盖旧文件。不要把 Cookie 文件发到群里或 Issue 里。

## 平台问题

### 抖音提示「浏览器启动后立即退出」/ 找不到浏览器

抖音详情解析需要本机安装 Chrome 或 Edge。若已安装仍报错，通常是安全软件拦截了「Python 子进程 → 浏览器」。可以把本程序加入信任/白名单，或把解释器放到项目目录外，例如 `copy .venv E:\venvs\multiplatform-downloader`，再用 `E:\venvs\multiplatform-downloader\Scripts\python.exe gui.py` 或 `douyin.py` 启动。不要为了运行程序而关闭杀毒软件。

### 小红书提示「笔记数据获取失败」

优先使用带 `xsec_token` 的分享短链，并先导出 `xhs_cookies.txt`。裸 `explore/{id}`、Cookie 过期或笔记被删除/隐藏都可能失败。

### 小红书视频有水印

部分笔记的网页端数据不再提供原始视频源，只能拿网页流，可能带作者号水印。程序会在日志里提示，不会伪造或去除平台后来加上的水印；图片和实况图仍优先原图。

### B站没有 4K / 1080P60 / 报 ffmpeg 错误

B站 1080P 无需 Cookie；4K、1080P60 需要大会员登录后重新导出 `bilibili_cookies.txt`。程序已固定 B站直连，绕过 Clash 等系统代理造成的 HTTP 412。合并音视频需要 `ffmpeg`：Windows exe 已内置；源码运行把 ffmpeg 放进项目 `ffmpeg/` 或加入系统 PATH。

### YouTube 报 HTTP Error 403 / Requested format is not available

403 多半是当前代理出口被 YouTube 临时限流：停止重试几分钟、换节点或更新 yt-dlp。`Requested format is not available` 常由登录态触发 SABR-only；程序会对登录态失败自动去掉 Cookie 重试一次，公开视频通常无需 `youtube_cookies.txt`，建议移走；会员或年龄限制内容仍可能需要登录。

### X 单条和主页批量有什么区别？

- 单条推文（`x.com/用户名/status/数字ID`）走 yt-dlp；配合 Cookie 与代理使用。视频优先按「分辨率 → 码率」选择最高档。
- 用户主页（`x.com/用户名`）走真实无头浏览器：从 `/media` 枚举视频推文，再滚主页时间线收集原图。GUI 可直接粘贴主页链接，在「X 主页批量」一行选择只下视频、只下图片、视频上限（0=不限）；输出到 `<保存目录>/<用户名>/`。
- 主页批量**必须**有 `twitter_cookies.txt` 和可用的 Chrome/Edge，并需要能访问 X 的代理。为降低风控，程序已限速；不要把失败后连续点击当作重试策略。

### Instagram 主页批量现在怎么工作？

程序会启动无头 Chrome/Edge，把 `instagram_cookies.txt` 注入临时会话，打开 `instagram.com/用户名` 滚 DOM 收集 `/用户名/p/…`、`/用户名/reel/…` 短码，再逐条取帖子数据（图集会提取全部媒体）。需要登录 Cookie、Chrome/Edge 和代理；默认最多 50 条。私密账号、Cookie 失效、页面改版或限流会失败，不要连续重试。2026-12-15 实测公开主页 2/2 条成功（按上限 2：3 张 jpg + 1 个 mp4），单帖 API 改用 `www.instagram.com/api/v1`。

### 贴了链接却提示「未找到 XX 链接」

为避免把登录 Cookie 发到第三方 host，程序只接受平台自己的域名和短链域名（如 `v.douyin.com`、`xhslink.com`、`youtu.be`、`x.com`、`b23.tv` 等）。站外域名即使文本里含有平台名字也会被拒绝。

## 使用与更新

### 「引导」里的 Cookie 状态靠谱吗？

程序会本地读取导出文件的格式、Cookie 名称和过期时间，提示「未导出 / 过期 / 不完整 / 即将过期」；它不会读取或显示 Cookie 值，也不会联网验证登录态。若提示不完整但下载仍正常可以忽略；如果平台要求重新登录或返回 401/403，最稳的是在浏览器重新登录后导出并覆盖旧文件。部分平台的实际登录 Cookie 名称可能随版本变化，这类检查只是提前提醒。

### 自动更新会直接替换正在运行的程序吗？

不会直接改正在运行的 exe，也不会生成脚本或自动重启。你确认后，程序才会下载 Release 的 exe 到 `%LOCALAPPDATA%\multiplatform-downloader\updates`，与 `SHA256SUMS.txt` 或 GitHub 提供的 SHA-256 核对一致，然后打开保存目录并提示你手动替换。校验不通过、下载不完整或源码运行时不会保存为可用更新，只给出提示或打开发布页。exe 尚未做商业代码签名，哈希校验只能证明下载内容与 Release 声明一致，不能替代发布者身份认证；若所在环境不允许运行未签名 exe，请自行从源码运行。

### 为什么刚下载的 exe 还提示更新？

更新检测比较程序内置的 `APP_VERSION` 与 GitHub 最新 Release。自己改源码但没有升版本号就打包，或直接下载了旧资产，都会重复提示；请下载最新 Release 并替换旧的 exe。

### 下载的文件存在哪里？会记录什么？

GUI 默认保存到程序目录的 `downloads/`，可点「选择目录」修改；X 主页批量保存到所选目录下的 `<用户名>/`。下载历史在程序目录的 `history.json`（时间、平台、链接前 100 字符、结果，最多 200 条），界面可查看或清空，不记录 Cookie。详见 [隐私说明](../PRIVACY.md)。

### 想贡献代码或报告 Bug？

先读 [CONTRIBUTING.md](../CONTRIBUTING.md)；提交日志或 Issue 前删掉 Cookie、私人链接和本机路径。安全漏洞请走私密渠道，见 [SECURITY.md](../SECURITY.md)。
