---
name: boss-daily-brief-playwright
description: >
  Boss直聘每日招聘工作流（Playwright版）。当用户说"帮我处理今天的Boss直聘"、"拉一下直聘的候选人"、
  "做今天的简历brief"、"Boss直聘日报"、"初筛候选人"、"直聘每日brief" 等类似说法时，
  立即触发本技能。完整流程包括：拉取聊天列表 → 批量获取简历 → AI生成汇总文档 →
  创建飞书云文档 → AI初筛并给出推荐等级 → 操作记录归档到文档。
  只要用户提到Boss直聘 + 任何处理/筛选/汇总动作，就应该触发本技能。
metadata:
  requires:
    bins: ["python3", "lark-cli"]
---

# Boss直聘每日简历Brief工作流（Playwright版）

> 本 Skill 使用 Python + Playwright 替代 opencli，通过持久化浏览器上下文自动管理登录态，
> 解决 Cookie 频繁过期需要手动刷新的问题。

## 用户配置（首次使用必填）

在正式开始前，先询问用户以下信息（若用户未主动提供）：

1. **飞书目标文件夹名称**：用于存放每日 brief 的飞书云盘文件夹名，例如 `boss直聘每日简历brief`
2. **本地保存路径（可选）**：是否需要同时保存一份本地 Markdown 文件？如需要，请提供目录路径；如不需要，跳过 Step 4

> 配置确认后方可继续。

---

## 前置条件

### 1. 安装 Playwright 爬虫（首次使用）

如果尚未安装，运行项目目录下的安装脚本：

```bash
bash <项目目录>/setup.sh
```

这会安装 Python playwright 包和 Chromium 浏览器。

安装后验证：`python3 <项目目录>/boss_crawler.py --help`

> **爬虫脚本位置**：`<项目目录>` 指 boss-daily-brief-playwright 所在目录，
> 可能是 `.claude/skills/boss-daily-brief-playwright/` 或其他用户指定路径。
> 用 `find ~ -name boss_crawler.py -path "*/boss-daily-brief-playwright/*" 2>/dev/null` 查找。

### 2. 登录 Boss直聘（首次使用）

```bash
python3 <项目目录>/boss_crawler.py login
```

这会打开一个 Chromium 浏览器窗口，用户在其中登录 Boss 直聘。
登录成功后按 Enter，会话自动保存到 `~/.boss-crawler/browser-data/`。

> 后续运行会自动复用保存的登录态，无需重复登录。
> 如果某次运行报登录失效，重新执行 `login` 即可。

### 3. 飞书授权（首次使用一次性完成）

lark-cli 需要以下所有权限，**在开始前一次性全部授权**，避免流程中途中断：

```bash
lark-cli auth login --scope "drive:drive:readonly docx:document:create docx:document:write_only docx:document:readonly" 2>&1
```

打开命令输出中的 `verification_url` 链接，完成飞书授权。授权成功后即可继续。

> **说明**：这4个权限分别用于：列出云盘文件夹、创建文档、写入文档内容、追加文档内容。

> 若命令输出的 URL 中 `flow_id` 被脱敏（显示为 `OOOOOOOO`），使用 `--no-wait` 模式获取授权信息，
> 然后用系统 `open` 命令打开 `verification_url`，再用 `--device-code` 完成轮询。

---

## 完整流程

### Step 1：验证登录态并拉取聊天列表

```bash
python3 <项目目录>/boss_crawler.py chatlist -f json 2>&1
```

- ✅ 成功：记录候选人列表，进入 Step 2
- ❌ 登录失效：运行 `python3 <项目目录>/boss_crawler.py login` 重新登录

记录每位候选人的：`name`、`job`（应聘职位）、`uid`、`last_time`

默认拉取最新 20 条，如需更多可加 `--limit 50`。

---

### Step 2：批量获取简历

> ✅ **Playwright 优势**：`batch-resume` 命令内置自动会话刷新，每拉取 3 个简历自动刷新一次，
> 无需手动干预。请求间隔也已自动随机化。

将候选人信息传入批量获取命令：

```bash
python3 <项目目录>/boss_crawler.py batch-resume \
  --uids "uid1,uid2,uid3,..." \
  --security-ids "sid1,sid2,sid3,..." \
  --names "姓名1,姓名2,姓名3,..." \
  -f json 2>&1
```

如果 `batch-resume` 命令不可用或报错，可逐个获取：

```bash
python3 <项目目录>/boss_crawler.py resume "<uid1>" --security-id "<sid1>" -f json 2>&1
python3 <项目目录>/boss_crawler.py resume "<uid2>" --security-id "<sid2>" -f json 2>&1
```

每条简历包含：`name`、`gender`、`age`、`experience`、`degree`、`active_time`、`work_history`、`education`、`expect`

---

### Step 3：AI 整理汇总为 Markdown

将所有候选人信息**按应聘职位分组**，每人生成固定格式：

```markdown
### 姓名
- **性别/年龄**：X · XX岁
- **学历/经验**：XX · XX年
- **活跃状态**：刚刚活跃 / 昨天 / 具体日期
- **期望**：城市 · 职位方向 · 薪资范围
- **工作经历**：
  - 时间　公司 · 职位
  - 时间　公司 · 职位
- **教育**：学校 · 专业 · 学历（年份）
```

文档开头注明：生成时间（今日日期）、候选人总数。

---

### Step 4：保存本地文件（可选）

若用户配置了本地保存路径，将 Markdown 保存到该路径下，文件名格式：

```
<用户指定目录>/boss-brief-YYYYMMDD.md
```

若用户未提供路径或明确表示不需要，**跳过此步骤**，直接进入 Step 5。

---

### Step 5：创建飞书云文档

**第一步：动态查找目标文件夹 token**

```bash
MSYS_NO_PATHCONV=1 lark-cli api GET /open-apis/drive/v1/files --as user
```

在返回的 `files` 数组中，找到 `type` 为 `folder` 且 `name` 与用户提供的文件夹名完全匹配的条目，取其 `token` 字段。

> 若未找到匹配文件夹，询问用户：文件夹是否在二级子目录中？或是否需要新建？

**第二步：创建文档**

```bash
lark-cli docs +create \
  --title "Boss直聘候选人简历Brief YYYYMMDD" \
  --folder-token "<动态获取到的folder_token>" \
  --markdown "<完整Markdown内容>" \
  --as user
```

记录返回的 `doc_id`，后续所有更新都用它。

---

### Step 6：AI 初筛并生成推荐等级

对每位候选人，综合评估以下三个维度：

| 维度 | 评估要点 |
|------|----------|
| 经验匹配度 | 工作经历是否与应聘职位直接相关，有无管理/专业技能经验 |
| 学历 | 本科/硕士/大专，学校背景是否支撑薪资预期 |
| 薪资合理性 | 期望薪资是否与经验/学历相符，是否超出市场范围 |

**推荐等级标准**：

| 等级 | 含义 | 行动 |
|------|------|------|
| ⭐⭐⭐⭐⭐ 强推 | 经验高度匹配，薪资合理 | 优先约谈 |
| ⭐⭐⭐⭐ 推荐 | 基本匹配，有明显亮点 | 优先约谈 |
| ⭐⭐⭐ 可约 | 部分匹配，需面试确认 | 可选择约谈 |
| ⭐⭐ 观望 | 匹配度弱，背景存疑 | 暂不操作 |
| ⭐ 不推荐 | 明显不合适（错位/经验不足/虚高） | 报告中列出 |
| ❌ 排除 | 完全不相关（投错职位等） | 报告中列出 |

生成初筛报告，格式：
- 各职位分组的候选人评级表（含核心判断一句话）
- 结尾附「优先约谈名单」汇总表（按优先级排序）

---

### Step 7：将初筛报告追加到飞书文档

```bash
lark-cli docs +update \
  --doc "<doc_id>" \
  --mode append \
  --as user \
  --markdown "<初筛报告Markdown>"
```

---

### Step 8：将操作记录追加到飞书文档

将本次结果追加到文档末尾，包含：
- 📋 不合适候选人列表（⭐ 不推荐 和 ❌ 排除，含判断原因）

```bash
lark-cli docs +update \
  --doc "<doc_id>" \
  --mode append \
  --as user \
  --markdown "<操作记录Markdown>"
```

---

## 完成后输出

告知用户：
1. 飞书文档链接（`https://www.feishu.cn/docx/<doc_id>`）
2. 优先约谈名单（⭐⭐⭐⭐ 及以上）
3. 不合适候选人列表（供参考）

---

## 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| `ModuleNotFoundError: playwright` | 未安装依赖 | `bash setup.sh` 或 `pip3 install playwright && python3 -m playwright install chromium` |
| 登录失效 / 空数据 | Cookie 过期 | `python3 boss_crawler.py login` 重新登录 |
| 批量拉简历中断 | 反爬触发 | `batch-resume` 已内置自动刷新和随机延迟，通常不会中断；如仍失败可加大间隔重试 |
| `lark-cli api` 返回 404 | Git Bash 路径转换问题 | 加 `MSYS_NO_PATHCONV=1` 前缀 |
| 飞书缺少某个 scope | 授权不完整 | 运行「前置条件 3」的一次性授权命令 |

## 与 opencli 版的区别

| 对比项 | opencli 版 | Playwright 版 |
|--------|-----------|--------------|
| Cookie 管理 | 依赖 Chrome 扩展，频繁过期需手动刷新 | 持久化浏览器上下文，自动保存/复用/刷新 |
| 批量稳定性 | 每拉几个就断，需人工介入 | 内置自动刷新+随机延迟，一口气拉完 |
| 依赖项 | opencli + Chrome 扩展 | Python + Playwright（自带 Chromium） |
| 反检测 | 无 | UA 伪装 + webdriver 属性隐藏 |
| Chrome 要求 | 必须保持 Chrome 打开 | 不需要，使用独立 Chromium 实例 |
