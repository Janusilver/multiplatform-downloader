# Linux 命令行使用（源码）

Linux 目前支持**源码运行命令行**，不提供免安装包。Windows 图形界面（GUI）仍是主要入口；Linux GUI 与打包不在当前支持范围内。

已在 Ubuntu 24.04（WSL2，Python 3.12、系统 ffmpeg、未安装 Chrome）实测离线测试、命令入口，以及 B站、YouTube、X 单条、Instagram 单条与小红书图文真实下载。

## 1. 环境

- Python 3.10+
- `ffmpeg`：B站 / YouTube 合并音视频需要（Ubuntu：`sudo apt install ffmpeg`）
- Chrome 或 Chromium：抖音、X 用户主页、Instagram 主页批量需要（安装到常见路径或 PATH 即可，例如 `google-chrome` / `chromium` / `/snap/bin/chromium`）
- Ubuntu 24.04 默认没有 `python3-venv`：先安装 `sudo apt update && sudo apt install -y python3 python3-venv python3-pip ffmpeg`

```bash
git clone https://github.com/Janusilver/multiplatform-downloader.git
cd multiplatform-downloader
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Cookie 文件放到项目根目录，文件名与 Windows 版一致：`douyin_cookies.txt`（必需）、`instagram_cookies.txt`（必需）、`twitter_cookies.txt`（X 主页批量必需，单条建议）、`xhs_cookies.txt`（建议）、`bilibili_cookies.txt`（可选；4K/1080P60 需大会员）、`youtube_cookies.txt`（公开视频可选）。

## 2. 命令行入口

```bash
.venv/bin/python douyin.py "分享链接"
.venv/bin/python xhs.py "分享链接"
.venv/bin/python bilibili.py "BV1xx411c7mD"        # 也可传完整链接 / av 号 / b23.tv 短链
.venv/bin/python youtube.py "视频或播放列表链接" --proxy http://127.0.0.1:7890
.venv/bin/python twitter.py "单条推文链接" --proxy http://127.0.0.1:7890
.venv/bin/python x_profile.py "https://x.com/jack" --videos-only --max 10 --proxy http://127.0.0.1:7890
.venv/bin/python instagram.py "帖子链接" --proxy http://127.0.0.1:7890
```

各脚本支持 `--help`。默认保存到脚本所在目录的 `downloads/`，可用 `-o` 指定目录；B站固定直连（不读系统代理），YouTube / X / Instagram 在需要时传 `--proxy`（例如 `http://127.0.0.1:7890`）；WSL2 NAT 下不能直接访问 Windows 的 `127.0.0.1:7890`，需要另行转发或使用镜像网络。抖音、X 主页与 Instagram 主页批量通过本机 Chrome/Chromium 做浏览器兜底。

## 3. 离线测试

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tests/test_urls.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
```

测试不联网、不启动浏览器、不读取真实 Cookie。

## 4. 实测范围

- 已在 WSL2 Ubuntu 24.04（Python 3.12、系统 ffmpeg）实测：73 unittest、57 URL 断言；12 个模块 import 成功；`bilibili.py` / `youtube.py` / `douyin.py` / `xhs.py` / `twitter.py` / `instagram.py` / `x_profile.py` 的 `--help` 退出码 0。
- 真实下载（输出均在 `/tmp` 临时目录，验证后已删除）：
  - **B站**：裸 BV 与 b23.tv 短链；72s 公开视频 28,199,489 B，1080×1920 H.264 + AAC，退出码 0。
  - **YouTube**：19s 公开视频 635,506 B，320×240 H.264 + AAC，退出码 0；带 Cookie 首试 SABR 失败后自动去 Cookie 重试成功（经代理）。
  - **X 单条**：36s 视频 3,972,109 B，1280×720 H.264 + AAC，退出码 0（经代理 + Cookie）。
  - **Instagram 单条**：6.2s 视频 239,837 B，360×640 H.264 + AAC，退出码 0（经代理 + Cookie）。
  - **小红书图文**：6/6 张 jpg，共约 15.9 MB，退出码 0（Cookie、直连）。
- **未在 Linux 实机验证**：Chrome/Chromium 未安装，`find_browser()` 返回 `None`，浏览器兜底路径（抖音详情、X 主页批量、Instagram 主页批量）未真启动；抖音、小红书视频、YouTube/X/Instagram 的播放列表/主页等其它形态也未逐一验证。Linux GUI 与免安装包不在本次范围。
- 代理实测使用 WSL2 临时的 `networkingMode=mirrored` 访问 Windows `127.0.0.1:7890`，完成后已恢复原 `.wslconfig`，临时 venv、测试媒体和缓存均已删除；这是测试环境步骤，不是产品要求。
