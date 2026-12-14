# 更新记录

面向用户的版本说明以 [GitHub Releases](https://github.com/Janusilver/multiplatform-downloader/releases) 为准；这里记录尚未发布的改动和概要。

## Unreleased

- 更新 README 界面截图为 v1.7.1：展示任务队列表格与进度区域（示例链接为假值）。
- 补记 v1.7.1 的四平台真实下载冒烟结果（见维护文档，不在公开文档写具体链接/作者）。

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
