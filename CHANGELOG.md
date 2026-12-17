# 更新记录

面向用户的版本说明以 [GitHub Releases](https://github.com/Janusilver/multiplatform-downloader/releases) 为准；这里记录尚未发布的改动和概要。

## Unreleased

- 修复小红书登录 Cookie 导出不全导致登录态无效：Cookie 导出扩展 v1.5 同时导出 `.rednote.com` 与 `.xiaohongshu.com`（manifest 补 rednote 权限）；下载端按登录指纹（`id_token` 优先，其次 `web_session`）选择域名组，避免同名 Cookie 冲突，GUI 与 CLI 同步。
- 修复小红书原始图片扩展名硬编码 `.jpg`：CDN 原始对象可能是 HEIC/PNG/WebP，现按文件魔数命名真实扩展名；真实 11 图帖子下载为 9 JPEG + 2 HEIC，全部尺寸匹配元数据、字节未转码。
- **画质优先改造**：小红书响应含 `video.consumer.originVideoKey` 时优先原始档；其余候选跨响应/编码组摊平，按像素数、码率、帧率、体积排序。修复把 `EF4[0]` 直接当最高清下成 720p 的问题，并在只有 EF4 的稀疏响应时重取一次候选、从匿名 rednote 备用入口尝试补取唯一原始档字段。
- 修复小红书最高档 EF5 是纯视频轨、旧逻辑会保存成无声 MP4：现在识别 `audioCodec`，从 `mediaV2.audio_stream.AAC` 选最高平均码率音轨，下载后 `ffmpeg -c copy` 无损封装并逐档回退；临时文件清理。真实样本选到 EF5 4K60 HEVC 2.863 Mbps + AAC-LC 192 kbps，3,915,131 B，双轨解码 0 错。
- YouTube / B站不再固定优先 H.264（实测会让 YouTube 从可用 VP9 4K 主动降到 AVC 1080p）：默认 `bv*+ba/b` + `res,fps,tbr` 排序；YouTube 高质量格式失败时明确回退 H.264。X 增加 fps 二级排序；Instagram 同分辨率候选取更高 fps/码率/体积；抖音按像素总数→fps→码率排序，且不把最高可用转码冒称原画。
- 修复小红书短链跳到 `rednote.com/login` 后丢失笔记：支持 `xhslink.cn` / `rednote.com`，从跳转链和 `redirectPath` 取回 note_id/xsec_token，不再只看最终 URL。
- 加固小红书图文原始图片取源：新增 `image_source_url()`，优先 `fileId`/`fileid`/`traceId`/`trace_id`，只有预览 URL 时才提取 token（并去掉日期前缀、`!` 变换与查询参数），统一请求不带 `imageView2` 的 CDN 原始对象，避免误用 WebP/q90 加工图；选源日志明确打印“图文原图”。补 2 条离线回归（当前 75 unittest）。
- 已存在同名旧文件不会自动替换；如需重新获取更高清版本，请先删除旧 mp4 再运行。
- **Linux 基础命令行支持**：新增跨平台 `bilibili.py`（完整链接 / 裸 BV/av 号 / b23.tv 短链，固定直连、临时 Cookie 副本、ffmpeg 合并与失败清理）；`douyin_browser.find_browser()` 补 PATH 与 `/snap/bin/chromium` 等 Linux 路径；补 `docs/LINUX.md`、中英 README 的 Linux 源码运行说明及 `tests/test_linux.py`。WSL2 Ubuntu 24.04 / Python 3.12 实测未登录 B站 72s 视频：28,199,489 B，ffmpeg 核对 1080×1920 H.264 + AAC，退出码 0。Linux GUI 与免安装包不在本次范围。
- Linux 实测补充（WSL2 Ubuntu 24.04，未装 Chrome）：真实下载验证 B站（裸 BV + b23.tv 短链）、YouTube 短样本、X 单条、Instagram 单条与小红书图文（6 张）；12 个模块 import 与 CLI `--help` 通过。抖音详情兜底、X/Instagram 主页批量等浏览器路径未在 Linux 实机验证；详见 `docs/LINUX.md`。
- 测试：77 unittest + 57 URL 断言；真实下载验证小红书最高档双轨（含旧文件跳过与无独立音轨时的无声兜底/次档回退）与 B站 GUI 质量优先档与 Linux B站 CLI。

## 1.7.4 — 2026-12-15

- Instagram 单帖接口改用不自动跟随 302：识别会话被服务端注销（`Set-Cookie: sessionid=deleted`）或跳登录/首页时直接提示重新导出 `instagram_cookies.txt`，不再报 `Maximum (30) redirects followed`；冷 Cookie 首次 302 带回新 Set-Cookie 时合并后重试一次。补 2 条回归测试（51 unittest）。
- 维护记录补充播放列表 2/2、X 主页混合模式、Reels 独立入口的补跑结果。

## 1.7.3 — 2026-12-15

- 修复抖音实况图只下到部分 mp4 仍显示全部成功：实况视频地址按 `watermark=0` 的官方 play 地址优先、其余候选回退，且下载不再携带 Cookie/Referer；封面与动图都成功才计为完成。实测 12 张实况图全部封面 + 12/12 mp4 成功。
- 修复 YouTube 播放列表带 Cookie 命中 SABR-only 时不回退：`ignoreerrors=True` 时按“是否落盘”触发去 Cookie 重试；取消/异常时清理新产生的 `.part/.ytdl`。
- 修复 X 用户主页批量返回 0 条：Chrome 158 默认 `HeadlessChrome` UA 被 x.com 403，现使用普通 Chrome UA。实测主页视频 1/1、图片 49/49。
- 修复下载更新包在真实 `curl_cffi.Response` 上崩溃（假响应测试未覆盖 context manager 差异）；改用 `closing()` 并实测下载 v1.7.2 资产 SHA-256 一致。
- 修复取消 B站下载残留 `.part` 文件；真实 GUI 取消后状态、重试按钮与清理均正常。

## 1.7.2 — 2026-12-15

- 修复批量任务“列表停在第一个、进度对不上”：同一行里的多条链接现在全部拆成任务；提示栏和任务表使用同一套链接识别与去重。
- 修复未识别行在开始前就被计为“已处理”的问题；现在开始后真正轮到时才标为失败并计入进度，提示栏会说明有几行无法识别。
- 任务表自动滚动跟随当前任务，不再只停在最上面 4 行。
- 更新 README 界面截图为 v1.7.2（示例链接为假值）；补记 v1.7.1 的四平台真实下载冒烟结果（维护文档）。

## 1.7.1 — 2026-12-15

- 恢复 Instagram 主页批量（CLI 与 GUI）：无头浏览器枚举主页帖子，再逐条下载帖内全部媒体；单帖 API 切换到 `www.instagram.com/api/v1` 修复旧主机返回失败。

## 1.7.0 — 2026-12-15

- 新增 X 用户主页批量下载（CLI 与 GUI）：可下载主页视频和原图，支持只视频 / 只图片 / 视频数量上限。
- X 单条视频增加分辨率与码率排序，优先更高档的 `http-*` 流。
- 新增离线回归测试、CI、`CONTRIBUTING.md`、`PRIVACY.md`、`SECURITY.md` 与 `docs/FAQ.md`。
- 修复小红书 `new Map([...])` 清洗遇到嵌套数组失败、抖音 Cookie 读取未关闭文件句柄。
- 许可证改为标准的 PolyForm Noncommercial License 1.0.0（源码可用、非商业使用）。
- 更新 README 首屏与中英文功能说明。
- GUI 增加任务队列表格、进度条、取消当前批次与只重试未完成项；yt-dlp 与 X 主页批量支持协作取消。
- 新增离线 Cookie 健康检查（过期 / 不完整 / 即将过期提示，不读取展示 Cookie 值），引导窗口可一键打开需要重导出的网站。
- 支持 SHA-256 校验的后台更新下载，校验通过后打开保存目录供手动替换；不生成脚本、不自动改动正在运行的程序，源码运行只打开发布页。
- 构建产物不再提交到 `main`；发布工作流生成并上传 `SHA256SUMS.txt`，GitHub Release 是唯一下载入口。

## 1.6.6 及更早版本

见 [Releases](https://github.com/Janusilver/multiplatform-downloader/releases)。
