#!/bin/bash
# Boss直聘 Playwright 爬虫 一键安装脚本

set -e

echo "[setup] 安装 Python 依赖..."
pip3 install -r "$(dirname "$0")/requirements.txt"

echo "[setup] 安装 Playwright 浏览器..."
python3 -m playwright install chromium

echo "[setup] 创建浏览器数据目录..."
mkdir -p ~/.boss-crawler/browser-data

echo "[setup] 安装完成！"
echo ""
echo "使用方法:"
echo "  1. 首次使用，先登录:  python3 $(dirname "$0")/boss_crawler.py login"
echo "  2. 拉取聊天列表:     python3 $(dirname "$0")/boss_crawler.py chatlist"
echo "  3. 获取简历:         python3 $(dirname "$0")/boss_crawler.py resume <uid>"
echo "  4. 批量获取简历:     python3 $(dirname "$0")/boss_crawler.py batch-resume --uids uid1,uid2,uid3"
