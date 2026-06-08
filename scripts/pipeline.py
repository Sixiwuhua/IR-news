"""每日采集管线：依次执行行情采集、新闻抓取、数据存储"""

import os
import sys
import json

from config import DATA_DIR, ARTICLES_DIR, INDEX_DIR, DB_PATH
from db import init_db, get_articles_by_category
from fetch_market import fetch_all_market_data
from fetch_news import fetch_all_news


def ensure_directories(data_dir=DATA_DIR, articles_dir=ARTICLES_DIR, index_dir=INDEX_DIR):
    """确保所有必要目录存在"""
    for d in [data_dir, articles_dir, index_dir]:
        os.makedirs(d, exist_ok=True)


def run_data_pipeline():
    """
    执行每日数据采集管线。

    Returns:
        dict: {
            "status": "ok" / "error",
            "market_data": {...},
            "news_data": {...},
            "db_path": str,
            "article_counts": {"stocks": int, "oil": int, "soe": int}
        }
    """
    print("=" * 50)
    print("IR News 每日数据采集开始")
    print("=" * 50)

    ensure_directories()

    # 初始化数据库
    init_db(DB_PATH)
    print(f"数据库: {DB_PATH}")

    # 采集行情数据
    market_data = fetch_all_market_data(DB_PATH)

    # 采集新闻
    news_data = fetch_all_news(DB_PATH)

    # 统计入库数量
    article_counts = {}
    for category in ["stocks", "oil", "soe"]:
        articles = get_articles_by_category(DB_PATH, category, hours=24)
        article_counts[category] = len(articles)

    print(f"\n入库统计: 股市 {article_counts['stocks']} 篇, "
          f"油价 {article_counts['oil']} 篇, 央企 {article_counts['soe']} 篇")
    print("=" * 50)
    print("数据采集完成，等待 Claude Code 处理")
    print("=" * 50)

    return {
        "status": "ok",
        "market_data": market_data,
        "news_data": news_data,
        "db_path": DB_PATH,
        "article_counts": article_counts,
    }


if __name__ == "__main__":
    result = run_data_pipeline()
    # 将结果写入文件供 Claude Code 读取（避免 Windows GBK 编码问题）
    result_path = os.path.join(DATA_DIR, "last_pipeline_result.json")
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, default=str, indent=2)
    print(f"\n结果已写入: {result_path}")
