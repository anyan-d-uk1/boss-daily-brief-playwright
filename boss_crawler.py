#!/usr/bin/env python3
"""Boss直聘 Playwright 爬虫 CLI — 替代 opencli boss 系列命令。

用法:
    python boss_crawler.py chatlist [--limit N]
    python boss_crawler.py resume <uid> [--format json|table]
    python boss_crawler.py login

持久化浏览器上下文保存在 ~/.boss-crawler/browser-data，登录状态自动保留。
"""

import argparse
import json
import os
import sys
import time
import re

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
USER_DATA_DIR = os.path.expanduser("~/.boss-crawler/browser-data")
BOSS_DOMAIN = "https://www.zhipin.com"
BOSS_CHAT_URL = f"{BOSS_DOMAIN}/web/boss/index"
BOSS_RESUME_API = f"{BOSS_DOMAIN}/wapi/zpboss/chat/geek/info"
BOSS_CHATLIST_API = f"{BOSS_DOMAIN}/wapi/zpboss/chat/list"

# ---------------------------------------------------------------------------
# 浏览器管理
# ---------------------------------------------------------------------------

def _launch_browser(headless: bool = True):
    """启动持久化浏览器上下文，复用登录态。"""
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    context = pw.chromium.launch_persistent_context(
        user_data_dir=USER_DATA_DIR,
        headless=headless,
        viewport={"width": 1280, "height": 800},
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        args=[
            "--disable-blink-features=AutomationControlled",
        ],
    )
    # 隐藏自动化痕迹
    for page in context.pages:
        _stealth(page)
    context.on("page", _stealth)
    return pw, context


def _stealth(page):
    """注入反检测脚本。"""
    try:
        page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            window.chrome = { runtime: {} };
        """)
    except Exception:
        pass


def _get_page(context):
    """获取或创建页面。"""
    if context.pages:
        return context.pages[0]
    return context.new_page()


def _ensure_logged_in(page) -> bool:
    """检测是否已登录，未登录则返回 False。"""
    page.goto(BOSS_CHAT_URL, wait_until="domcontentloaded", timeout=15000)
    time.sleep(2)
    # 如果被重定向到登录页面，说明未登录
    if "/web/user/" in page.url or "/login" in page.url:
        return False
    # 检查页面是否有聊天列表相关元素
    try:
        page.wait_for_selector(".chat-list, .message-list, .user-list", timeout=5000)
        return True
    except Exception:
        # 可能页面结构不同，通过 API 验证
        return "boss" in page.url


def _refresh_session(page):
    """刷新页面以续期 Cookie。"""
    page.goto(BOSS_CHAT_URL, wait_until="domcontentloaded", timeout=15000)
    time.sleep(2)


# ---------------------------------------------------------------------------
# API 请求（通过浏览器上下文发送，自带 Cookie）
# ---------------------------------------------------------------------------

def _api_request(page, url: str, params: dict = None) -> dict:
    """通过 page.evaluate 发送 fetch 请求，自带当前页面 Cookie。"""
    query = ""
    if params:
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{url}?{query}"

    result = page.evaluate(f"""
        async () => {{
            const resp = await fetch("{url}", {{
                credentials: "include",
                headers: {{
                    "Accept": "application/json",
                    "X-Requested-With": "XMLHttpRequest",
                }}
            }});
            return await resp.json();
        }}
    """)
    return result


def _api_request_with_retry(page, url: str, params: dict = None, max_retries: int = 2) -> dict:
    """带自动刷新重试的 API 请求。"""
    for attempt in range(max_retries + 1):
        result = _api_request(page, url, params)
        code = result.get("code", -1)
        if code == 0:
            return result
        # 登录态失效
        if code in (1, 100, 302, 403):
            if attempt < max_retries:
                print(f"[boss-crawler] Cookie 过期，自动刷新页面（第{attempt+1}次重试）...",
                      file=sys.stderr)
                _refresh_session(page)
                time.sleep(2)
                continue
            else:
                print("[boss-crawler] Cookie 多次刷新仍失败，请重新登录: python boss_crawler.py login",
                      file=sys.stderr)
                sys.exit(1)
        # 其他错误直接返回
        return result
    return result


# ---------------------------------------------------------------------------
# 命令: login
# ---------------------------------------------------------------------------

def cmd_login(_args):
    """打开浏览器让用户手动登录 Boss 直聘。"""
    print("[boss-crawler] 正在打开浏览器，请手动登录 Boss 直聘...")
    pw, context = _launch_browser(headless=False)
    page = _get_page(context)
    page.goto(BOSS_CHAT_URL, wait_until="domcontentloaded", timeout=30000)

    print("[boss-crawler] 请在浏览器中完成登录。登录成功后，请回到终端按 Enter 键继续...")
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        pass

    if _ensure_logged_in(page):
        print("[boss-crawler] 登录成功！会话已保存。")
    else:
        print("[boss-crawler] 未检测到登录状态，请重试。")

    context.close()
    pw.stop()


# ---------------------------------------------------------------------------
# 命令: chatlist
# ---------------------------------------------------------------------------

def cmd_chatlist(args):
    """拉取聊天列表。"""
    pw, context = _launch_browser(headless=True)
    page = _get_page(context)

    # 先导航到 Boss 页面，建立 Cookie 上下文
    _refresh_session(page)

    limit = args.limit
    candidates = []
    page_num = 1

    while len(candidates) < limit:
        result = _api_request_with_retry(page, BOSS_CHATLIST_API, {
            "page": str(page_num),
            "pageSize": "20",
        })

        data = result.get("zpData", result.get("data", {}))
        friend_list = data.get("result", data.get("friendList", []))

        if not friend_list:
            break

        for item in friend_list:
            geek = item.get("friendInfo", item)
            candidates.append({
                "name": geek.get("name", ""),
                "job": geek.get("jobTitle", geek.get("expectPosition", "")),
                "uid": geek.get("encryptUid", geek.get("uid", geek.get("encryptGeekId", ""))),
                "last_time": geek.get("lastMsgTime", geek.get("updateTime", "")),
                "security_id": geek.get("securityId", ""),
            })

            if len(candidates) >= limit:
                break

        page_num += 1
        time.sleep(1)  # 请求间隔，避免触发反爬

    context.close()
    pw.stop()

    if args.format == "json":
        print(json.dumps(candidates, ensure_ascii=False, indent=2))
    else:
        # 表格输出
        print(f"{'Name':<10} {'Job':<16} {'Last_time':<12} {'Uid'}")
        print("-" * 80)
        for c in candidates:
            print(f"{c['name']:<10} {c['job']:<16} {c['last_time']:<12} {c['uid']}")
        print(f"\n{len(candidates)} items")


# ---------------------------------------------------------------------------
# 命令: resume
# ---------------------------------------------------------------------------

def cmd_resume(args):
    """获取候选人简历。"""
    pw, context = _launch_browser(headless=True)
    page = _get_page(context)

    _refresh_session(page)

    uid = args.uid
    # Boss 直聘简历 API
    result = _api_request_with_retry(page, BOSS_RESUME_API, {
        "encryptUid": uid,
        "securityId": args.security_id or "",
    })

    data = result.get("zpData", result.get("data", {}))
    geek_info = data.get("geekInfo", data.get("baseInfo", data))
    work_history = data.get("geekWorkExpList", data.get("workHistory", []))
    edu_list = data.get("geekEduExpList", data.get("education", []))
    expect = data.get("geekExpect", data.get("expect", {}))

    # 格式化工作经历
    work_str_parts = []
    for w in work_history:
        company = w.get("company", w.get("companyName", ""))
        position = w.get("positionName", w.get("position", ""))
        start = w.get("startDate", w.get("startTime", ""))
        end = w.get("endDate", w.get("endTime", "至今"))
        work_str_parts.append(f"{start}-{end}  {company} · {position}")
    work_str = "\\n".join(work_str_parts)

    # 格式化教育经历
    edu_str_parts = []
    for e in edu_list:
        school = e.get("school", e.get("schoolName", ""))
        major = e.get("major", "")
        degree = e.get("degreeName", e.get("degree", ""))
        start = e.get("startDate", e.get("startTime", ""))
        end = e.get("endDate", e.get("endTime", ""))
        edu_str_parts.append(f"{start}-{end}  {school} · {major} · {degree}")
    edu_str = "\\n".join(edu_str_parts) if edu_str_parts else ""

    # 期望信息
    if isinstance(expect, dict):
        city = expect.get("cityName", expect.get("city", ""))
        pos = expect.get("positionName", expect.get("position", ""))
        salary = expect.get("salaryDesc", expect.get("salary", ""))
        expect_str = f"{city} · {pos} {salary}".strip()
    elif isinstance(expect, list) and expect:
        e = expect[0]
        city = e.get("cityName", e.get("city", ""))
        pos = e.get("positionName", e.get("position", ""))
        salary = e.get("salaryDesc", e.get("salary", ""))
        expect_str = f"{city} · {pos} {salary}".strip()
    else:
        expect_str = ""

    resume = {
        "name": geek_info.get("geekName", geek_info.get("name", "")),
        "gender": geek_info.get("genderName", geek_info.get("gender", "")),
        "age": geek_info.get("ageDesc", geek_info.get("age", "")),
        "experience": geek_info.get("experienceName", geek_info.get("experience", "")),
        "degree": geek_info.get("degreeName", geek_info.get("degree", "")),
        "active_time": geek_info.get("activeTimeDesc", geek_info.get("activeTime", "")),
        "work_history": work_str,
        "education": edu_str,
        "job_chatting": geek_info.get("expectPosition", geek_info.get("jobTitle", "")),
        "expect": expect_str,
    }

    context.close()
    pw.stop()

    if args.format == "json":
        print(json.dumps([resume], ensure_ascii=False, indent=2))
    else:
        for k, v in resume.items():
            print(f"{k}: {v}")


# ---------------------------------------------------------------------------
# 命令: batch-resume
# ---------------------------------------------------------------------------

def cmd_batch_resume(args):
    """批量获取简历，自动处理 Cookie 过期。"""
    pw, context = _launch_browser(headless=True)
    page = _get_page(context)

    _refresh_session(page)

    uids = args.uids.split(",")
    security_ids = args.security_ids.split(",") if args.security_ids else [""] * len(uids)
    names = args.names.split(",") if args.names else [""] * len(uids)

    results = []
    fail_count = 0

    for i, uid in enumerate(uids):
        uid = uid.strip()
        sid = security_ids[i].strip() if i < len(security_ids) else ""
        name = names[i].strip() if i < len(names) else ""

        if name:
            print(f"[boss-crawler] 正在获取 {name} 的简历 ({i+1}/{len(uids)})...", file=sys.stderr)

        result = _api_request_with_retry(page, BOSS_RESUME_API, {
            "encryptUid": uid,
            "securityId": sid,
        })

        data = result.get("zpData", result.get("data", {}))
        if not data or result.get("code", -1) != 0:
            print(f"[boss-crawler] 获取 {name or uid} 失败: {result.get('message', '未知错误')}",
                  file=sys.stderr)
            fail_count += 1
            continue

        geek_info = data.get("geekInfo", data.get("baseInfo", data))
        work_history = data.get("geekWorkExpList", data.get("workHistory", []))
        edu_list = data.get("geekEduExpList", data.get("education", []))
        expect = data.get("geekExpect", data.get("expect", {}))

        work_str_parts = []
        for w in work_history:
            company = w.get("company", w.get("companyName", ""))
            position = w.get("positionName", w.get("position", ""))
            start = w.get("startDate", w.get("startTime", ""))
            end = w.get("endDate", w.get("endTime", "至今"))
            work_str_parts.append(f"{start}-{end}  {company} · {position}")

        edu_str_parts = []
        for e in edu_list:
            school = e.get("school", e.get("schoolName", ""))
            major = e.get("major", "")
            degree = e.get("degreeName", e.get("degree", ""))
            start = e.get("startDate", e.get("startTime", ""))
            end = e.get("endDate", e.get("endTime", ""))
            edu_str_parts.append(f"{start}-{end}  {school} · {major} · {degree}")

        if isinstance(expect, list) and expect:
            expect = expect[0]
        if isinstance(expect, dict):
            city = expect.get("cityName", expect.get("city", ""))
            pos = expect.get("positionName", expect.get("position", ""))
            salary = expect.get("salaryDesc", expect.get("salary", ""))
            expect_str = f"{city} · {pos} {salary}".strip()
        else:
            expect_str = ""

        resume = {
            "name": geek_info.get("geekName", geek_info.get("name", "")),
            "gender": geek_info.get("genderName", geek_info.get("gender", "")),
            "age": geek_info.get("ageDesc", geek_info.get("age", "")),
            "experience": geek_info.get("experienceName", geek_info.get("experience", "")),
            "degree": geek_info.get("degreeName", geek_info.get("degree", "")),
            "active_time": geek_info.get("activeTimeDesc", geek_info.get("activeTime", "")),
            "work_history": "\\n".join(work_str_parts),
            "education": "\\n".join(edu_str_parts),
            "job_chatting": geek_info.get("expectPosition", geek_info.get("jobTitle", "")),
            "expect": expect_str,
        }
        results.append(resume)

        # 每获取 3 个简历后主动刷新一次，防止 Cookie 过期
        if (i + 1) % 3 == 0 and i + 1 < len(uids):
            print(f"[boss-crawler] 已获取 {i+1} 个，主动刷新会话...", file=sys.stderr)
            _refresh_session(page)
            time.sleep(1)
        else:
            time.sleep(1.5 + (i % 3) * 0.5)  # 随机化间隔

    context.close()
    pw.stop()

    print(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\n[boss-crawler] 完成: 成功 {len(results)}, 失败 {fail_count}", file=sys.stderr)


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Boss直聘 Playwright 爬虫 CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command")

    # login
    sub.add_parser("login", help="打开浏览器手动登录 Boss 直聘")

    # chatlist
    p_chat = sub.add_parser("chatlist", help="拉取聊天列表")
    p_chat.add_argument("--limit", type=int, default=20, help="拉取数量 (默认 20)")
    p_chat.add_argument("-f", "--format", choices=["json", "table"], default="table")

    # resume
    p_resume = sub.add_parser("resume", help="获取候选人简历")
    p_resume.add_argument("uid", help="候选人 encryptUid")
    p_resume.add_argument("--security-id", default="", help="候选人 securityId")
    p_resume.add_argument("-f", "--format", choices=["json", "table"], default="json")

    # batch-resume
    p_batch = sub.add_parser("batch-resume", help="批量获取简历（自动续期 Cookie）")
    p_batch.add_argument("--uids", required=True, help="逗号分隔的 uid 列表")
    p_batch.add_argument("--security-ids", default="", help="逗号分隔的 securityId 列表")
    p_batch.add_argument("--names", default="", help="逗号分隔的姓名列表（用于日志）")
    p_batch.add_argument("-f", "--format", choices=["json", "table"], default="json")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    os.makedirs(USER_DATA_DIR, exist_ok=True)

    if args.command == "login":
        cmd_login(args)
    elif args.command == "chatlist":
        cmd_chatlist(args)
    elif args.command == "resume":
        cmd_resume(args)
    elif args.command == "batch-resume":
        cmd_batch_resume(args)


if __name__ == "__main__":
    main()
