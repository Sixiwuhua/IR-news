"""新闻抓取：RSS + 网页"""

import re
import time
import feedparser
import requests
from datetime import datetime, timedelta
from lxml import html

from config import RSS_SOURCES, WEB_SOURCES, LOOKBACK_HOURS, MAX_ARTICLES_PER_SOURCE, REQUEST_TIMEOUT
from db import insert_article
from utils import detect_language

# 每种分类的关键词，用于过滤无关文章
CATEGORY_KEYWORDS = {
    "stocks": [
        "股市", "A股", "上证", "深证", "创业板", "纳斯达克", "标普", "道指",
        "恒生", "港股", "牛市", "熊市", "涨停", "跌停", "IPO", "分红",
        "stock", "NASDAQ", "S&P", "index", "market", "Fed", "加息", "降息",
    ],
    "oil": [
        "油价", "原油", "WTI", "布伦特", "OPEC", "产油", "能源", "成品油",
        "oil", "crude", "brent", "barrel", "petroleum", "EIA",
    ],
    "soe": [
        "央企", "国资委", "市值管理", "国有企业", "国资", "控股上市公司",
        "重组整合", "并购", "回购", "增持", "考核", "改革",
    ],
}


def should_include_article(title, category):
    """判断文章是否属于目标分类"""
    if not title:
        return False
    keywords = CATEGORY_KEYWORDS.get(category, [])
    title_lower = title.lower()
    for kw in keywords:
        if kw.lower() in title_lower:
            return True
    return False


def parse_datetime_flexible(dt_str):
    """灵活解析多种日期格式"""
    if not dt_str:
        return datetime.now().isoformat()
    if isinstance(dt_str, time.struct_time):
        dt_str = time.strftime("%Y-%m-%d %H:%M:%S", dt_str)
    # 尝试多种常见格式
    formats = [
        "%a, %d %b %Y %H:%M:%S %z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(str(dt_str), fmt).isoformat()
        except (ValueError, TypeError):
            continue
    return datetime.now().isoformat()


def parse_rss_feed(url, category, lookback_hours):
    """解析单个 RSS 源，返回符合条件的文章列表"""
    articles = []
    try:
        feed = feedparser.parse(url)
        if feed.bozo and not feed.entries:
            print(f"  [RSS] {url} 解析失败: {feed.bozo_exception}")
            return articles

        cutoff = datetime.now() - timedelta(hours=lookback_hours)
        count = 0

        for entry in feed.entries:
            if count >= MAX_ARTICLES_PER_SOURCE:
                break

            title = entry.get("title", "")
            if not should_include_article(title, category):
                continue

            pub_time = entry.get("published", entry.get("updated", ""))
            pub_str = parse_datetime_flexible(pub_time)

            try:
                pub_dt = datetime.fromisoformat(pub_str)
                if pub_dt < cutoff:
                    continue
            except (ValueError, TypeError):
                pass

            link = entry.get("link", "")
            summary = entry.get("summary", entry.get("description", ""))
            summary_clean = re.sub(r'<[^>]+>', '', summary)[:2000] if summary else ""

            articles.append({
                "title": title.strip(),
                "source": feed.feed.get("title", url),
                "url": link,
                "category": category,
                "published_at": pub_str,
                "raw_text": summary_clean,
                "source_grade": _get_grade_for_feed(url, category),
            })
            count += 1

    except Exception as e:
        print(f"  [RSS] {url} 异常: {e}")

    return articles


def _get_grade_for_feed(url, category):
    """根据 URL 查找配置中的来源分级"""
    for source in RSS_SOURCES.get(category, []):
        if source["url"] == url:
            return source["grade"]
    return "C"


def fetch_web_page(url):
    """抓取单个网页，提取文本内容"""
    try:
        resp = requests.get(url, timeout=REQUEST_TIMEOUT, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        resp.raise_for_status()
        tree = html.fromstring(resp.content)
        texts = tree.xpath("//p/text() | //div[@class='content']//text() | //article//text()")
        return "\n".join(t.strip() for t in texts if t.strip())
    except Exception as e:
        print(f"  [WEB] {url} 抓取失败: {e}")
        return ""


def fetch_web_sources(db_path):
    """抓取配置中的网页来源"""
    articles = []
    for category, sources in WEB_SOURCES.items():
        for source in sources:
            print(f"  [WEB] 抓取 {source['name']}: {source['url']}")
            text = fetch_web_page(source["url"])
            if text:
                articles.append({
                    "title": f"{source['name']} — {category}动态",
                    "source": source["name"],
                    "url": source["url"],
                    "category": category,
                    "published_at": datetime.now().isoformat(),
                    "raw_text": text[:5000],
                    "source_grade": source["grade"],
                })
            time.sleep(1)
    return articles


def fetch_all_news(db_path):
    """一键抓取所有新闻"""
    print("[fetch_all_news] 开始采集新闻...")

    all_articles = {}

    for category, sources in RSS_SOURCES.items():
        cat_articles = []
        for source in sources:
            print(f"  [RSS] {source['name']}: {source['url']}")
            articles = parse_rss_feed(source["url"], category, LOOKBACK_HOURS)
            cat_articles.extend(articles)
            time.sleep(0.5)

        for art in cat_articles:
            art["language"] = detect_language(art.get("raw_text", art["title"]))
            insert_article(db_path, {
                "title": art["title"],
                "source": art["source"],
                "url": art["url"],
                "category": art["category"],
                "published_at": art.get("published_at"),
                "source_grade": art.get("source_grade", "C"),
                "language": art.get("language", "zh"),
            })

        all_articles[category] = cat_articles
        print(f"    → {len(cat_articles)} 篇文章入库")

    web_articles = fetch_web_sources(db_path)
    for art in web_articles:
        art["language"] = detect_language(art.get("raw_text", art["title"]))
        insert_article(db_path, {
            "title": art["title"],
            "source": art["source"],
            "url": art["url"],
            "category": art["category"],
            "published_at": art.get("published_at"),
            "source_grade": art.get("source_grade", "A"),
            "language": art.get("language", "zh"),
        })
    all_articles["web"] = web_articles

    return all_articles
