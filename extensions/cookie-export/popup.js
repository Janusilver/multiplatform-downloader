// 多平台 Cookie 导出：抖音 / 小红书 / B站 / YouTube / X / Instagram（Netscape 格式，含 HttpOnly）
const SITES = {
  'btn-dy':  { domain: '.douyin.com',       file: 'douyin_cookies.txt',   name: '抖音' },
  // 小红书现会把网页登录跳转到 rednote.com，登录态 Cookie 存在新域；旧域仍可能有游客/兼容 Cookie。
  // 两域一起导，避免只导旧域拿到 loggedIn=false 的无效登录态。
  'btn-xhs': { domains: ['.rednote.com', '.xiaohongshu.com'], file: 'xhs_cookies.txt', name: '小红书' },
  // B站 4K / 1080P60 只对大会员登录态开放，未登录最高 1080P。
  'btn-bili': { domain: '.bilibili.com',    file: 'bilibili_cookies.txt', name: 'B站' },
  // YouTube 的登录态跨两个域：`.youtube.com` 放 VISITOR_INFO1_LIVE/LOGIN_INFO 一类，
  // 而 Google 账号的 SID/SAPISID/__Secure-*PSID 系列在 `.google.com` 上（实测 Edge 配置即如此）。
  // 只导 youtube.com 会缺认证 Cookie，yt-dlp 认不出登录态，故两域一起导。
  'btn-yt':  { domains: ['.youtube.com', '.google.com'], file: 'youtube_cookies.txt', name: 'YouTube' },
  'btn-tw':  { domain: '.x.com',            file: 'twitter_cookies.txt',  name: 'X' },
  'btn-ig':  { domain: '.instagram.com',    file: 'instagram_cookies.txt', name: 'Instagram' },
};

async function exportSite(btnId) {
  const status = document.getElementById('status');
  const site = SITES[btnId];
  try {
    const domains = site.domains || [site.domain];
    const lists = await Promise.all(domains.map((d) => chrome.cookies.getAll({ domain: d })));
    const cookies = lists.flat();
    if (!cookies.length) {
      const host = domains[0].replace(/^\./, 'www.');
      status.textContent = `没找到${site.name} Cookie。请先打开并登录对应网站（${host}），再点一次。`;
      return;
    }
    const lines = ['# Netscape HTTP Cookie File'];
    for (const c of cookies) {
      if (!c.name) continue; // 个别平台有无名字的畸形 Cookie，导出会破坏格式，跳过
      const secure = c.secure ? 'TRUE' : 'FALSE';
      // domain 带前导点 = domain cookie（所有子域生效）；不带 = host-only cookie。
      // Netscape 第二字段必须如实反映，否则 Python http.cookiejar 断言崩溃（yt-dlp 读 cookie 报 invalid format）
      const includeSub = c.domain.startsWith('.') ? 'TRUE' : 'FALSE';
      const expires = Math.floor(c.expirationDate || 0);
      const row = [c.domain, includeSub, c.path, secure, expires, c.name, c.value].join('\t');
      // HttpOnly Cookie 按 Netscape 格式加前缀，本地工具才能识别
      lines.push((c.httpOnly ? '#HttpOnly_' : '') + row);
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    await chrome.downloads.download({ url, filename: site.file });
    status.textContent = `✅ 已导出 ${cookies.length} 条 ${site.name} Cookie → ${site.file}\n放到 exe / 项目根目录即可。`;
  } catch (e) {
    status.textContent = '出错: ' + e.message;
  }
}

for (const id of Object.keys(SITES)) {
  document.getElementById(id).addEventListener('click', () => exportSite(id));
}
