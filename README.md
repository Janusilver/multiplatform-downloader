# multiplatform-downloader · 多平台媒体归档工具

**Windows 上开箱即用的本地下载工具；Linux 可运行命令行（源码，见 [Linux 说明](docs/LINUX.md)）。** 粘贴分享链接，下载 **抖音 / 小红书 / B站 / YouTube / X (Twitter) / Instagram** 的图片、图集、实况图与视频。

[![Latest release](https://img.shields.io/github/v/release/Janusilver/multiplatform-downloader?label=release)](https://github.com/Janusilver/multiplatform-downloader/releases/latest)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-orange)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/github/actions/workflow/status/Janusilver/multiplatform-downloader/tests.yml?branch=main&label=tests)](https://github.com/Janusilver/multiplatform-downloader/actions/workflows/tests.yml)
[![Windows GUI](https://img.shields.io/badge/Windows-GUI-0078D4?logo=windows)](https://github.com/Janusilver/multiplatform-downloader/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Janusilver/multiplatform-downloader/total?label=downloads)](https://github.com/Janusilver/multiplatform-downloader/releases)

**[⬇ 下载最新 Windows 版](https://github.com/Janusilver/multiplatform-downloader/releases/latest) · [快速上手](#快速上手) · [常见问题](docs/FAQ.md) · [English](README.en.md)**

> 仅供个人学习、研究与归档。请只下载你有权保存的内容，不要二次传播或商用；下载内容的权利归原作者与平台所有。

![主界面](docs/gui-main.png)

## 为什么用它

- **中文平台支持细**：抖音图集原图、实况图（封面 jpg + 动图 mp4）；小红书图文取不带 `imageView2` 的 CDN 原始图片对象（不是 WebP 预览/加工图；JPEG/HEIC 等原始格式按实际字节保留扩展名）与实况图；B站 1080P/4K 视频与音轨自动合并。
- **画质优先**：小红书拿到 `originVideoKey` 时优先保存原始档；否则按实际分辨率/帧率/码率选最高可用档，EF5 纯视频会自动配最高独立 AAC 无损合并。YouTube、B站不再固定先挑 H.264；YouTube 最高质量档失败时会明确回退到兼容档，抖音则取平台返回的最高可用转码档。
- **批量下载有状态**：粘贴整段分享文案也能识别链接；任务队列逐条显示等待 / 进行中 / 成功 / 失败 / 已取消，支持取消当前批次、只重试未完成项；也有剪贴板提示、下载历史和 X 用户主页媒体批量。
- **本地运行**：没有自建服务器、账号系统、广告或遥测。Cookie 只用于访问对应平台，详见 [隐私说明](PRIVACY.md)。
- **开箱即用**：Windows 发布包内置 Python、yt-dlp、curl_cffi、ffmpeg，不需要先装编程环境；内置首次使用引导与 Cookie 导出扩展。
- **带校验的更新**：启动时检查新版；可后台下载更新包并校验 SHA-256，通过后打开保存目录供手动替换，不自动改动正在运行的程序。

## 支持范围

| 平台 | 可下载内容 | Cookie | 说明 |
|---|---|---|---|
| **抖音** | 图集无水印原图、实况图、无水印视频 | 必需 | 需本机有 Chrome / Chromium 或 Edge 做签名兜底 |
| **小红书** | 图文原图、实况图 mp4、视频（原档优先、最高可用视频 + 独立音轨自动合并） | 建议 | 部分笔记网页流视频可能带作者号水印；请用分享链接 |
| **B站** | 视频 + 音轨自动合并，按分辨率/帧率/码率取最高可用档 | 不登录最高 1080P；4K / 1080P60 需大会员 | 无需手动传代理，程序固定直连避免 412 |
| **YouTube** | 单条、Shorts、播放列表、App 分享的 Mix；最高质量优先，失败可回退 H.264 兼容档 | 公开视频通常不需要 | 国内通常需代理；列表默认最多 20 条 |
| **X (Twitter)** | 单条推文；用户主页批量（视频 + `name=orig` 原图） | 单条建议；主页批量必需 | 主页批量需 Chrome/Chromium/Edge、代理；可选只视频/只图片/视频上限 |
| **Instagram** | 单条帖子 / Reels、用户主页批量（图集全部媒体） | 必需 | 主页批量用无头浏览器枚举帖子，默认最多 50 条；需 Chrome/Chromium/Edge 和代理 |

平台公开且当前账号可访问原始档时优先取原档；没有原档就取最高可用的视频与音轨，不把低档伪装成原画。平台只提供压缩预览或带水印流时，程序不会伪造无水印版本，也不会绕过 DRM、付费墙或访问权限。接口受平台改版影响，失败时先看 [常见问题](docs/FAQ.md)。

## 快速上手

1. **下载**：[最新 Releases](https://github.com/Janusilver/multiplatform-downloader/releases/latest) 的 `multiplatform-downloader.exe`。用同页的 `SHA256SUMS.txt` 校验完整性：

   ```powershell
   Get-FileHash .\multiplatform-downloader.exe -Algorithm SHA256
   ```

   exe 目前**没有商业代码签名**，SmartScreen 可能提示未知发布者；只从本仓库 Releases 下载，不要为此关闭杀毒软件。首次启动解压可能需要几秒到几十秒。
2. **装 Cookie 导出扩展**：打开程序点「引导」→「安装扩展（复制并打开目录）」→ 浏览器打开 `edge://extensions/`（Chrome 是 `chrome://extensions/`）→ 开启「开发人员模式」→「加载解压缩的扩展」→ 选刚打开的 `cookie-export` 文件夹。
3. **导出需要的 Cookie**：打开并登录对应网站，点扩展图标导出；把 txt 放到 exe 旁边，重启程序。至少：抖音要 `douyin_cookies.txt`；X 主页批量要 `twitter_cookies.txt`；Instagram 单条要 `instagram_cookies.txt`。其他按上表可选。Cookie 通常几周过期，失效后重新导出即可。
4. **下载**：回到程序粘贴链接（支持整段分享文案、多行以及剪贴板提示），点「开始下载」。队列区会逐条显示状态，可取消当前批次或只重试未完成项。默认保存到程序目录的 `downloads/`，可在窗口里改目录；X 主页批量保存到 `<保存目录>/<用户名>/`。

> 文件保存到 exe 同目录的 `downloads\`（X 主页批量在子目录），脚本则保存到脚本所在目录的 `downloads/`。Cookie 可以放 exe 旁、它的上级目录或当前工作目录；首次识别后需要重启程序。详细排查见 [docs/FAQ.md](docs/FAQ.md)。

## 源码运行与测试

要求 Python 3.10+。Windows 上可完整运行 GUI；Linux 已在 WSL2 Ubuntu 24.04 实测离线测试、B站/YouTube/X 单条/Instagram 单条真实下载与小红书图文下载；抖音详情兜底、X/Instagram 主页批量等浏览器依赖与 GUI 未在 Linux 实机验证，详见 [Linux 说明](docs/LINUX.md)；macOS 未测试。

**Windows：**

```powershell
git clone https://github.com/Janusilver/multiplatform-downloader.git
cd multiplatform-downloader
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe gui.py
```

**Linux（命令行）：**

```bash
sudo apt install -y python3 python3-venv python3-pip ffmpeg
git clone https://github.com/Janusilver/multiplatform-downloader.git
cd multiplatform-downloader
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bilibili.py "BV1xx411c7mD"
```

- B站 / YouTube 音视频合并需要 `ffmpeg`：放进项目 `ffmpeg/`（Windows 为 `ffmpeg.exe`）或系统 PATH；打包依赖见 `requirements-build.txt`。
- 抖音、X 与 Instagram 主页批量需本机 Chrome / Chromium 或 Edge。
- 离线测试不会联网、不启动浏览器、不读取真实 Cookie：

  ```powershell
  .venv\Scripts\python.exe tests\test_urls.py
  .venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
  ```

### 命令行入口

```powershell
.venv\Scripts\python.exe douyin.py "分享链接"
.venv\Scripts\python.exe xhs.py "分享链接"
.venv\Scripts\python.exe bilibili.py "BV1xx411c7mD"
.venv\Scripts\python.exe instagram.py "帖子链接"
.venv\Scripts\python.exe twitter.py "单条推文链接"
.venv\Scripts\python.exe x_profile.py "https://x.com/jack" --videos-only --max 10
.venv\Scripts\python.exe youtube.py "视频或播放列表链接"
```

Linux 下把 `.venv\Scripts\python.exe` 换成 `.venv/bin/python`，完整环境/命令见 [Linux 说明](docs/LINUX.md)。各脚本支持 `--help`。`bilibili.py` 接受完整链接、裸 BV/av 号与 b23.tv 短链，固定直连并用 ffmpeg 合并音视频。`x_profile.py` 还支持 `--images-only`、`--ids-only`、`-o`、`-c`、`--proxy`；`--max` 只限制视频推文数量（0=不限），主页批量需要 `twitter_cookies.txt`。GUI 中对应的 X 主页选项在输入框下方。

## 已知限制

- **X 主页批量**依赖登录 Cookie、代理与无头浏览器，平台风控、页面结构或 Cookie 过期都可能让它失败；不要连续重试。GUI 会校验输入并给出明确提示。
- **Instagram 主页批量**用无头浏览器枚举主页帖子后逐条下载，需要登录 Cookie、Chrome/Chromium/Edge 和代理；私密账号、Cookie 失效、页面改版或限流都可能失败，默认最多 50 条。单帖 API 主机切换为 `www.instagram.com/api/v1`（旧 `i.instagram.com` 实测返回失败）。
- **小红书视频**只有部分入口/响应的 `originVideoKey` 会暴露原始档（优先取它，匿名备用入口可能被跳登录）；没有原档时取最高可用转码，网页流可能带作者号水印。抖音本次样本也没有暴露原档字段，最高可用档不等于原画。
- Unicode 路径、代理与安全软件可能影响浏览器启动；若报「浏览器启动后立即退出」，见 [FAQ](docs/FAQ.md)。
- 更新包需有 Release 提供的 SHA-256 才允许下载，校验通过后只打开发布目录由用户手动替换；源码运行只打开发布页。当前没有商业代码签名，SHA-256 只验证完整性，不代表已认证发布者身份。
- 本项目是**源码可用的非商业项目**，不是 OSI 开源项目；所有发布均在本地运行，请勿用于商业再分发。详见下方许可。

## 隐私、安全与贡献

- [PRIVACY.md](PRIVACY.md)：本机保存哪些数据、会访问哪些网络、Cookie 如何处理。
- [SECURITY.md](SECURITY.md)：漏洞私下报告方式；**不要在公开 Issue 中贴 Cookie 或私人链接**。
- [CONTRIBUTING.md](CONTRIBUTING.md)：开发环境、测试要求、文档同步与 PR 约定。
- [docs/FAQ.md](docs/FAQ.md)：SmartScreen、Cookie、平台限流、ffmpeg 等常见问题。

## 许可与免责声明

- 本项目代码、扩展与文档采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)**：允许个人学习、研究和非商业使用，禁止商业用途；这不是 OSI 批准的开源许可证。需要商业授权请先联系维护者。
- 下载的图片、视频、实况图等**不属于本项目**，版权归原作者与平台所有。仅限个人归档，请勿二次传播或商用。
- 程序依赖平台公开或登录后可访问的接口，可能随时失效；不提供任何担保。请遵守所在地区法律与平台条款。
