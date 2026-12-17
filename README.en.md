# multiplatform-downloader · Local media archiver

**A ready-to-run Windows downloader with source-run Linux CLI support (see the [Linux guide](docs/LINUX.md)).** Paste a share link and save images, galleries, Live Photos and videos from **Douyin (Chinese TikTok), Xiaohongshu (RedNote), Bilibili, YouTube, X (Twitter) and Instagram** in one local desktop window.

[![Latest release](https://img.shields.io/github/v/release/Janusilver/multiplatform-downloader?label=release)](https://github.com/Janusilver/multiplatform-downloader/releases/latest)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-orange)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/github/actions/workflow/status/Janusilver/multiplatform-downloader/tests.yml?branch=main&label=tests)](https://github.com/Janusilver/multiplatform-downloader/actions/workflows/tests.yml)
[![Windows GUI](https://img.shields.io/badge/Windows-GUI-0078D4?logo=windows)](https://github.com/Janusilver/multiplatform-downloader/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Janusilver/multiplatform-downloader/total?label=downloads)](https://github.com/Janusilver/multiplatform-downloader/releases)

**[⬇ Download latest Windows build](https://github.com/Janusilver/multiplatform-downloader/releases/latest) · [Quick start](#quick-start) · [FAQ](docs/FAQ.md) · [中文](README.md)**

> Personal study, research and archiving only. Download only content you have the right to save; do not redistribute or use commercially. Downloaded media remains the property of its creators and platforms.

![Main window](docs/gui-main.png)

## Why this project

- **Careful support for Chinese platforms**: Douyin galleries and Live Photos (cover jpg + motion mp4); Xiaohongshu fetches the raw CDN image object without `imageView2` parameters (not WebP previews or processed derivatives; original JPEG/HEIC formats keep their real extensions), plus Live Photos; Bilibili 1080P/4K video with audio merged automatically.
- **Quality first**: Xiaohongshu prefers the original file when `originVideoKey` is exposed; otherwise it ranks actual resolution/fps/bitrate and muxes the best video-only EF5 tier with the highest standalone AAC track. YouTube and Bilibili no longer default to H.264; YouTube explicitly falls back to a compatible format only if the quality-first format fails. Douyin saves the highest available transcoded tier and does not label it as the original.
- **Visible batch progress**: paste a whole share message, a multi-line queue or a clipboard link; each task shows waiting / running / succeeded / failed / cancelled; cancel the current batch or retry only unfinished items. Download history and X profile batches with filters are included.
- **Local-first**: no project-operated server, account system, ads or telemetry. Cookies are used only with their matching platforms; see [PRIVACY.md](PRIVACY.md).
- **Ready to run**: the Windows release bundles Python, yt-dlp, curl_cffi and ffmpeg, plus a first-run guide and a cookie-export browser extension.
- **Verified updates**: update checks run at startup; the app can download an update in the background and verify SHA-256, then open its folder for manual replacement. It never modifies the running exe.

## Supported platforms

| Platform | What it downloads | Cookie | Notes |
|---|---|---|---|
| **Douyin** | Original gallery images, Live Photos, videos | Required | Chrome, Chromium or Edge is needed for the browser-signature fallback |
| **Xiaohongshu** | Original images, Live Photo mp4, videos (original file when exposed; best available video + standalone audio muxed) | Recommended | Some web-stream videos may include the creator's platform watermark; use a share link |
| **Bilibili** | Video + audio merged, highest available resolution/fps/bitrate tier | None up to 1080P; 4K / 1080P60 needs a Premium cookie | Forced direct connection avoids HTTP 412 through a system proxy |
| **YouTube** | Single video, Shorts, playlists, App-shared Mix links; best quality first with an explicit H.264 compatibility fallback | Usually none for public videos | A proxy is normally needed outside supported regions; playlists default to 20 items |
| **X (Twitter)** | Single tweets; user-profile batches (videos + `name=orig` images) | Recommended for single tweets; required for profile batches | Profile batches need Chrome/Chromium/Edge and a proxy; options include videos-only, images-only and a video limit |
| **Instagram** | Single posts / Reels and user-profile batches (all carousel media) | Required | Profile batches enumerate posts in a headless browser, 50 items by default; need Chrome/Chromium/Edge and a proxy |

When the original file is publicly available to the current account, it is preferred; otherwise the tool takes the best available video and audio and never passes a lower tier off as the original. Where a platform exposes only a compressed preview or a watermarked stream, the tool does not fabricate a clean copy and does not bypass DRM, paywalls or access controls. Platform changes can break extractors; check the [FAQ](docs/FAQ.md).

## Quick start

1. **Download** `multiplatform-downloader.exe` from the [latest release](https://github.com/Janusilver/multiplatform-downloader/releases/latest), then verify it against that release's `SHA256SUMS.txt`:

   ```powershell
   Get-FileHash .\multiplatform-downloader.exe -Algorithm SHA256
   ```

   The exe is **not commercially code-signed**, so SmartScreen may show an unknown publisher. Download only from this repository's Releases and never disable antivirus software to run it. First launch can take several seconds because the single-file bundle is extracted.
2. **Install the cookie-export extension**: open the app, click the guide button (Chinese label「引导」), choose the install-extension button, then open `edge://extensions/` (Chrome: `chrome://extensions/`), enable Developer mode, choose “Load unpacked” and select the opened `cookie-export` folder.
3. **Export the cookies you need**: log in to the relevant site, click the extension icon and export. Place the txt file next to the exe and restart the app. At minimum: `douyin_cookies.txt` for Douyin, `twitter_cookies.txt` for X profile batches, and `instagram_cookies.txt` for Instagram single posts. Others are optional as listed above. Cookies normally expire after a few weeks; re-export after they stop working.
4. **Download**: paste links into the window (whole share messages, multiple lines and clipboard detection are supported), then click the start button. The queue shows each task's status; cancel the batch or retry only unfinished tasks. Files go to `downloads/` next to the exe by default and the output folder can be changed; X profile batches use `<output folder>/<username>/`.

> For CLI scripts, files go to `downloads/` next to the script. Cookie lookup checks the exe folder, its parent, or the current working directory; restart after exporting your first cookie. Troubleshooting is in [docs/FAQ.md](docs/FAQ.md) (Chinese).

## Run from source and test

Python 3.10+ is required. The GUI is fully exercised on Windows. On Linux, offline tests, real downloads from Bilibili, YouTube, single X posts and single Instagram posts, and a Xiaohongshu image note were verified on Ubuntu 24.04 (WSL2); browser-dependent paths (Douyin detail fallback, X/Instagram profile batches) and the GUI were not verified on Linux hardware — see the [Linux guide](docs/LINUX.md); macOS is untested.

**Windows:**

```powershell
git clone https://github.com/Janusilver/multiplatform-downloader.git
cd multiplatform-downloader
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe gui.py
```

**Linux (CLI):**

```bash
sudo apt install -y python3 python3-venv python3-pip ffmpeg
git clone https://github.com/Janusilver/multiplatform-downloader.git
cd multiplatform-downloader
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bilibili.py "BV1xx411c7mD"
```

- Video/audio merging for Bilibili or YouTube needs `ffmpeg` in the project's `ffmpeg/` folder (`ffmpeg.exe` on Windows) or on PATH. Build dependencies are listed in `requirements-build.txt`.
- Douyin, X and Instagram profile batches need Chrome, Chromium or Edge.
- Offline tests never use the network, launch a browser or read real cookies:

  ```powershell
  .venv\Scripts\python.exe tests\test_urls.py
  .venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
  ```

### Command line

```powershell
.venv\Scripts\python.exe douyin.py "share link"
.venv\Scripts\python.exe xhs.py "share link"
.venv\Scripts\python.exe bilibili.py "BV1xx411c7mD"
.venv\Scripts\python.exe instagram.py "post link"
.venv\Scripts\python.exe twitter.py "single tweet link"
.venv\Scripts\python.exe x_profile.py "https://x.com/jack" --videos-only --max 10
.venv\Scripts\python.exe youtube.py "video or playlist link"
```

On Linux, use `.venv/bin/python` instead of `.venv\Scripts\python.exe`; see the [Linux guide](docs/LINUX.md) for the full setup and command list. Every script supports `--help`. `bilibili.py` accepts full links, bare BV/av IDs and b23.tv short links, forces a direct connection and merges audio/video with ffmpeg. `x_profile.py` also accepts `--images-only`, `--ids-only`, `-o`, `-c` and `--proxy`; `--max` limits only video tweets (0 = unlimited), and profile batches need `twitter_cookies.txt`. The matching options appear below the input box in the GUI.

## Known limitations

- **X profile batches** depend on a login cookie, a working proxy and a headless browser. Rate limits, DOM changes or expired cookies can break them; do not retry continuously. The GUI validates input and explains missing prerequisites.
- **Instagram profile batches** enumerate profile posts in headless Chrome/Chromium/Edge and download each post's full media. They need the login cookie and proxy; private accounts, expired cookies, DOM changes or rate limits can fail. The single-post API host is now `www.instagram.com/api/v1` (the old `i.instagram.com` host failed in live testing).
- Some **Xiaohongshu videos** expose `originVideoKey` only on certain entries/responses (the anonymous fallback may redirect to login). Without an original file the tool takes the highest available transcode, which may carry the creator's watermark. Douyin's tested detail response also did not expose an original-file field: “highest available” is not “original quality”.
- Paths, proxy settings and security software may affect browser startup. If the browser exits immediately, see [docs/FAQ.md](docs/FAQ.md) (Chinese).
- Updates are only downloaded when the Release provides a SHA-256; after verification the app just opens the download folder for manual replacement, and source runs only open the release page. There is no commercial code-signing certificate yet, so SHA-256 verifies integrity, not the publisher's identity.
- This is a **source-available, noncommercial project**, not an OSI-approved open-source project. See the license below.

## Privacy, security and contributing

- [PRIVACY.md](PRIVACY.md) (Chinese): what is stored locally, what network endpoints are used and how cookies are handled.
- [SECURITY.md](SECURITY.md) (Chinese): private vulnerability reporting. **Never paste cookies or private links into a public issue.**
- [CONTRIBUTING.md](CONTRIBUTING.md) (Chinese): development setup, test requirements, documentation sync and PR conventions.
- [docs/FAQ.md](docs/FAQ.md) (Chinese): SmartScreen, cookies, platform limits, ffmpeg and more.

## License and disclaimer

- Project code, extension and documentation are licensed under the **[PolyForm Noncommercial License 1.0.0](LICENSE)**. Personal study, research and other noncommercial use are permitted; commercial use is not. This is not an OSI-approved open-source license; contact the maintainer for commercial permission.
- Downloaded images, videos and Live Photos are **not part of this project** and remain the property of their creators and platforms. Keep them for personal archiving only; do not redistribute or use commercially.
- Extractors rely on platform endpoints that may change or disappear. The software is provided without warranties; follow applicable laws and platform terms.
