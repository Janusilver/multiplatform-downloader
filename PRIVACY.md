# 隐私说明

本项目是一个**本地运行**的桌面下载工具，没有自建服务器、账号系统、遥测、广告或统计 SDK。作者不会收到你的链接、Cookie、下载内容或使用记录。

## 存在本机的内容

- **Cookie 文件**：浏览器扩展把平台 Cookie 导出为 `*_cookies.txt`，由你放到程序或脚本旁边。文件包含完整登录凭据，请按密码同等对待，不要上传、粘贴或发给其他人。
- **下载历史**：`history.json` 位于程序目录，保存时间、平台、链接（最多前 100 字符）和成功/失败结果，最多 200 条，供界面的「历史」窗口使用。
- **首次使用状态**：`%LOCALAPPDATA%\multiplatform-downloader\state.json`（非 Windows 为用户主目录下的同类路径）只记录引导是否关闭等偏好。
- **扩展文件**：「安装扩展」会把它复制到 `%LOCALAPPDATA%\multiplatform-downloader\cookie-export`，方便你从浏览器加载。
- **临时浏览器目录**：抖音解析与 X 主页批量会启动无头浏览器，使用系统临时目录下的独立配置（退出时应清理，异常退出可能残留）。运行期间，导出的 X Cookie 会被注入这个临时浏览器会话，不会改动你日常浏览器的登录态。
- **更新包**：确认更新后，程序从本仓库 GitHub Release 下载 exe 到 `%LOCALAPPDATA%\multiplatform-downloader\updates` 并校验 SHA-256，通过后打开该目录供你手动替换。程序不会自动改动正在运行的 exe；未通过校验的下载不会保留为可用更新。
- **错误日志**：未捕获的 GUI 异常写入程序目录的 `error.log`。日志可能包含链接或错误响应，公开前请先脱敏。

以上文件都不应提交到 Git；仓库的 `.gitignore` 已排除 Cookie、历史、下载内容、构建产物和日志。

## 网络连接

程序只会按你的操作发起网络请求：

- 访问你选择下载的平台及其图片/视频 CDN，以及 `yt-dlp` 使用的对应平台接口；
- 启动时访问 GitHub 的公开接口检查新版：`https://api.github.com/repos/Janusilver/multiplatform-downloader/releases/latest`，不携带 Cookie；只有你确认后才下载 Release 的 exe 和公开的 `SHA256SUMS.txt`；
- 如果你在界面或命令行配置了代理，上述流量会经过该代理；
- 浏览器扩展只在本地通过 `chrome.cookies` 读取所选域名的 Cookie、通过 `chrome.downloads` 保存到浏览器下载目录，**不发起网络请求**。

Cookie 会发送给对应的平台，作为登录请求的一部分——这是下载的必需步骤；它们不会被发送给作者或额外的第三方分析服务。通过不可信代理访问时，代理可以看到流量，请自行评估网络环境。

## 公开反馈时

提交 Issue、讨论或日志前请删除 Cookie、`password`、`token`、`auth_token`、`ct0`、`sessionid` 等凭据以及私人链接。怀疑 Cookie 已泄露时，请立刻在对应平台退出登录/撤销会话并重新导出。

更详细的安全报告方式见 [SECURITY.md](SECURITY.md)。
