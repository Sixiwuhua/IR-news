#!/usr/bin/env python
"""每日自动推送脚本 —— 采集数据 + 生成摘要 + 推送到飞书
   由 Windows 任务计划程序在每天 7:30 触发，无需 Claude Code"""

import sys
import os
import json
import time
from datetime import date, timedelta

# 路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE_DIR, "scripts"))

import httpx
from config import DB_PATH, FEISHU_APP_ID, FEISHU_APP_SECRET, DATA_DIR
from db import init_db, get_articles_by_category
from fetch_market import fetch_all_market_data
from fetch_news import fetch_all_news

# 用户 open_id（推送目标）
TARGET_OPEN_ID = "ou_23ecbb67ed8c560fedd647f25fe08c92"

# ── 飞书 Token ──
def get_token():
    resp = httpx.post("https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal", json={
        "app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET,
    })
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"Token失败: {data}")
    return data["tenant_access_token"]


def send_card(open_id, card_json):
    token = get_token()
    resp = httpx.post(
        "https://open.feishu.cn/open-apis/im/v1/messages",
        params={"receive_id_type": "open_id"},
        json={"receive_id": open_id, "msg_type": "interactive", "content": card_json},
        headers={"Authorization": f"Bearer {token}"},
    )
    return resp.json()


def send_text(open_id, text):
    token = get_token()
    resp = httpx.post(
        "https://open.feishu.cn/open-apis/im/v1/messages",
        params={"receive_id_type": "open_id"},
        json={"receive_id": open_id, "msg_type": "text", "content": json.dumps({"text": text})},
        headers={"Authorization": f"Bearer {token}"},
    )
    return resp.json()


# ── 主流程 ──
def main():
    today = date.today()
    yesterday = today - timedelta(days=1)
    date_str = today.isoformat()
    yday_str = yesterday.isoformat()

    print(f"[daily_push] 开始 {date_str} 的每日推送...")

    # 1. 数据采集
    init_db(DB_PATH)
    market = fetch_all_market_data(DB_PATH)
    news = fetch_all_news(DB_PATH)

    # 2. 校对
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE articles SET confidence='high',verified_by='auto' WHERE source_grade='A'")
    conn.execute("UPDATE articles SET confidence='medium',verified_by='auto' WHERE source_grade='B' AND confidence IS NULL")
    conn.execute("UPDATE articles SET confidence='low',verified_by='auto' WHERE source_grade='C' AND confidence IS NULL")
    conn.commit()
    conn.close()

    # 3. 汇总统计
    stocks_count = len(get_articles_by_category(DB_PATH, "stocks", hours=48))
    oil_count = len(get_articles_by_category(DB_PATH, "oil", hours=48))
    soe_count = len(get_articles_by_category(DB_PATH, "soe", hours=48))
    total = stocks_count + oil_count + soe_count

    high_count = 0
    conn = sqlite3.connect(DB_PATH)
    high_count = conn.execute("SELECT count(*) FROM articles WHERE confidence='high'").fetchone()[0]
    conn.close()

    # 4. 行情摘要
    market_lines = []
    for snap in market.get("ashare_snaps", []):
        arrow = "📉" if snap["change_pct"] < 0 else "📈"
        market_lines.append(f"{arrow} {snap['index_name']} {snap['close_price']:,.2f}  {snap['change_pct']:+.2f}%")
    for snap in market.get("us_snaps", []):
        arrow = "📉" if snap["change_pct"] < 0 else "📈"
        market_lines.append(f"{arrow} {snap['index_name']} {snap['close_price']:,.2f}  {snap['change_pct']:+.2f}%")
    for snap in market.get("hk_snaps", []):
        arrow = "📉" if snap["change_pct"] < 0 else "📈"
        market_lines.append(f"{arrow} {snap['index_name']} {snap['close_price']:,.2f}  {snap['change_pct']:+.2f}%")

    oil_lines = []
    for snap in market.get("oil_snaps", []):
        arrow = "📉" if snap["change_pct"] < 0 else "📈"
        oil_lines.append(f"{arrow} {snap['contract']} \${snap['close_price']:.2f}  {snap['change_pct']:+.2f}%")

    # 5. 构建卡片
    market_text = "\n".join(market_lines[:9])
    oil_text = "\n".join(oil_lines) if oil_lines else "暂无数据"

    card = {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": f"📊 IR News 每日资讯 {date_str}"},
            "template": "blue"
        },
        "elements": [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**📈 全球股市**\n{market_text}\n\n"
                        f"**🛢️ 国际油价**\n{oil_text}\n\n"
                        f"**📊 数据统计**\n"
                        f"共采集 {total} 篇 | ✅高置信度 {high_count} 篇\n"
                        f"股市 {stocks_count} | 油价 {oil_count} | 央企 {soe_count}"
                    )
                }
            },
            {
                "tag": "action",
                "actions": [
                    {"tag": "button", "text": {"tag": "plain_text", "content": "📖 股市详情"}, "type": "primary", "value": {"action": "detail_stocks"}},
                    {"tag": "button", "text": {"tag": "plain_text", "content": "🛢️ 油价详情"}, "type": "default", "value": {"action": "detail_oil"}},
                    {"tag": "button", "text": {"tag": "plain_text", "content": "🏢 央企详情"}, "type": "default", "value": {"action": "detail_soe"}},
                ]
            },
            {"tag": "hr"},
            {"tag": "note", "elements": [{"tag": "plain_text", "content": f"🤖 自动推送 {date_str} | 回复「展开 N」读全文 | 回复「搜索」查更多"}]}
        ]
    }

    # 6. 发送
    card_str = json.dumps(card, ensure_ascii=False)
    result = send_card(TARGET_OPEN_ID, card_str)
    print(f"[daily_push] 卡片推送: code={result.get('code')}, msg={result.get('msg')}")

    # 7. 记录日志
    log_file = os.path.join(DATA_DIR, "push_log.txt")
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"{date_str} 推送完成 | 文章 {total} 篇 | 卡片: {result.get('code')}\n")

    print(f"[daily_push] 完成！")
    return result


if __name__ == "__main__":
    main()
