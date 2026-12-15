# 参与贡献

感谢愿意改进项目！这是以 Windows 桌面使用为主的小型个人项目，优先接受**小而明确、可离线验证**的改动。

> 提交 Pull Request 即表示你同意将贡献按本仓库的 [PolyForm Noncommercial License 1.0.0](LICENSE) 发布。本项目是源码可用的非商业项目，不是 OSI 定义的开源项目；如果希望用于商业用途，请先与维护者确认。

## 开始开发

1. 使用 Python 3.10+，在项目根目录创建 `.venv` 并安装依赖：

   ```powershell
   py -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements-build.txt
   ```

2. 运行现有离线测试：

   ```powershell
   .venv\Scripts\python.exe tests\test_urls.py
   .venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
   ```

3. 启动源码 GUI：

   ```powershell
   .venv\Scripts\python.exe gui.py
   ```

Linux 上可用系统 Python 运行命令行脚本（Ubuntu 24.04/WSL2 已实测离线测试、`bilibili.py`、B站/YouTube/X 单条/Instagram 单条真实下载与小红书图文下载；抖音详情兜底、X/Instagram 主页批量等浏览器路径未在 Linux 实机验证，见 [docs/LINUX.md](docs/LINUX.md)）；GUI 与 `.bat` 只在 Windows 完整实测。B站/YouTube 合并音视频需要 `ffmpeg`，抖音与 X 主页批量需要 Chrome 或 Chromium。

## 提交前检查

- 不提交 `*_cookies.txt`、下载内容、`history.json`、`error.log`、真实的视频/用户链接或其他隐私数据；测试使用合法格式的**假值**。
- 新行为要有不联网的回归测试；不要依赖真实账号 Cookie、真实平台或网络时好时坏的接口。
- 改 `AGENTS.md` 后必须同步 `CLAUDE.md`（两份保持完全一致）。
- 用户可见行为或命令变化时，同步更新 `README.md`、`README.en.md` 和相关 `--help` 文案。
- 保持现有代码风格，修改范围贴合问题；不要顺手重构无关逻辑。
- 提交 PR 前运行测试与 `git diff --check`，说明改了什么、怎么验证、哪些真实联网部分没有验证。

## 提交与 PR

- 从最新 `main` 切功能分支，一个小主题一个 PR；提交信息尽量说明用户可见的变化。
- 不要把真实 Cookie 放进日志、截图或测试输出。请从示例中移除个人路径和链接。
- 功能会受平台页面/接口变更影响。若遇到反爬、登录墙或限流，先记录可复现的最小现象，不要通过无限重试或绕过访问控制来"修复"。
- 不确定的大功能可先开一个 Issue/Discussion 描述目标、用户场景和验证方式，再动手实现。

## 发布

发布由维护者执行：更新 `gui.py` 的 `APP_VERSION` → 更新 `CHANGELOG.md` → 运行构建和测试 → 在 GitHub Actions 手动构建 → 推送 `vX.Y.Z` 标签生成 GitHub Release 与校验文件。不要把新的 exe 再提交到 `main`。
