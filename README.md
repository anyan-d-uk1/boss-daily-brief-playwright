# Boss直聘每日简历Brief（Playwright版）

> **实验性项目** — Boss 直聘的反自动化机制会检测 Playwright 浏览器并触发自动登出，
> 导致此方案目前**无法正常使用**。建议使用 [opencli 改进版](https://github.com/anyan-d-uk1/boss-daily-brief-opencli)，
> 通过 Chrome 扩展桥接真实浏览器 + 自动刷新 Cookie 的方式实现稳定批量抓取。

基于 Python + Playwright 的 Boss 直聘招聘工作流 Claude Code Skill，尝试替代 [opencli 版](https://github.com/viy1204/boss-daily-brief)。

## 已知问题

Boss 直聘的安全策略能识别 Playwright 自动化浏览器，即使加了反检测伪装（UA 伪装、隐藏 webdriver 属性），
仍会触发 `/wapi/zppassport/user/logout` 自动登出。需要更高级的反检测方案才能绕过。

## 设计思路（供参考）

| 对比项 | opencli 版 | Playwright 版 |
|--------|-----------|--------------|
| Cookie 管理 | 依赖 Chrome 扩展，频繁过期需手动刷新 | 持久化浏览器上下文，自动保存/复用/刷新 |
| 批量稳定性 | 每拉几个就断，需人工介入 | 内置自动刷新+随机延迟（理论上一口气拉完） |
| 依赖项 | opencli + Chrome 扩展 | Python + Playwright（自带 Chromium） |
| 反检测 | 无（使用真实浏览器） | UA 伪装 + webdriver 属性隐藏（不够） |

## 安装

```bash
# 克隆项目
git clone https://github.com/anyan-d-uk1/boss-daily-brief-playwright.git

# 一键安装
bash setup.sh
```

### 作为 Claude Code Skill 安装

**项目级别**（推荐）：
```bash
mkdir -p .claude/skills/boss-daily-brief-playwright
cp SKILL.md boss_crawler.py setup.sh requirements.txt .claude/skills/boss-daily-brief-playwright/
```

**用户级别**：
```bash
mkdir -p ~/.claude/skills/boss-daily-brief-playwright
cp SKILL.md boss_crawler.py setup.sh requirements.txt ~/.claude/skills/boss-daily-brief-playwright/
```

## 使用

### 首次登录
```bash
python3 boss_crawler.py login
```
在弹出的浏览器中登录 Boss 直聘，登录后按 Enter 保存会话。

### CLI 命令
```bash
# 拉取聊天列表
python3 boss_crawler.py chatlist -f json

# 获取单个简历
python3 boss_crawler.py resume <uid> -f json

# 批量获取简历（自动续期 Cookie）
python3 boss_crawler.py batch-resume --uids "uid1,uid2,uid3" --names "张三,李四,王五" -f json
```

### Claude Code 触发
安装 Skill 后，对 Claude Code 说：
- "帮我处理今天的Boss直聘"
- "拉一下直聘的候选人"
- "做今天的简历brief"

## 依赖

- Python 3.8+
- Playwright (`pip3 install playwright`)
- lark-cli（飞书文档集成）

## License

MIT
