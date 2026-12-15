# Linux 命令行使用（源码）

Linux 目前支持**源码运行命令行**，不提供免安装包。Windows 图形界面（GUI）仍是主要入口；Linux GUI 与打包不在当前支持范围内。

已在 Ubuntu 24.04（WSL2，Python 3.12、系统 ffmpeg）实测离线测试与 B站真实下载。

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

- 已在 WSL2 Ubuntu 24.04（Python 3.12、系统 ffmpeg）实测：73 unittest、57 URL 断言、B站裸 BV 与 b23.tv 短链真实下载（1080×1920 H.264 + AAC、退出码 0）。
- **未在 Linux 实机验证**：YouTube / X / Instagram（需要可用代理与 Cookie）、抖音/小红书真实下载；Chrome/Chromium 的 PATH 发现逻辑只有单测，WSL 没有浏览器故浏览器兜底未真启动。Linux GUI 不在本次范围。
