"""新闻抓取：AKShare 新闻函数 + 网页抓取（RSS 源已全部失效）"""

import re
import time
import os
import requests
from datetime import datetime, timedelta, timezone
from lxml import html

from config import WEB_SOURCES, LOOKBACK_HOURS, MAX_ARTICLES_PER_SOURCE, REQUEST_TIMEOUT
from db import insert_article
from utils import detect_language

# 彻底禁用代理
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"
for _env_var in list(os.environ.keys()):
    if "proxy" in _env_var.lower():
        os.environ.pop(_env_var, None)

# 每种分类的关键词
CATEGORY_KEYWORDS = {
    "stocks": [
        "股市", "A股", "上证", "深证", "创业板", "纳斯达克", "标普", "道指",
        "恒生", "港股", "牛市", "熊市", "涨停", "跌停", "IPO", "分红",
        "利率", "降息", "加息", "央行", "通胀", "GDP", "PMI",
        "stock", "NASDAQ", "S&P", "index", "market", "Fed", "美联储",
        "大盘", "收盘", "开盘", "板块", "成交量", "资金", "沪指",
    ],
    "oil": [
        "油价", "原油", "WTI", "布伦特", "OPEC", "产油", "能源", "成品油",
        "oil", "crude", "brent", "barrel", "petroleum", "EIA",
        "减产", "增产", "石油", "天然气", "炼油",
    ],
    "soe": [
        "央企", "国资委", "市值管理", "国有企业", "国资", "控股上市公司",
        "重组整合", "并购", "回购", "增持", "考核", "改革",
        "国企", "国有资产", "混合所有制", "中央企业",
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


def _to_naive(dt_obj):
    """将带时区的 datetime 转为 naive datetime (本地时间)"""
    if dt_obj is None:
        return None
    if hasattr(dt_obj, 'tzinfo') and dt_obj.tzinfo is not None:
        return dt_obj.replace(tzinfo=None)
    return dt_obj


def _save_and_insert(db_path, articles_batch):
    """将文章批量写入数据库，返回实际入库数量"""
    count = 0
    for art in articles_batch:
        art["language"] = detect_language(art.get("raw_text", art.get("title", "")))
        pub_at = art.get("published_at", datetime.now().isoformat())
        if isinstance(pub_at, datetime):
            pub_at = pub_at.isoformat()
        row_id = insert_article(db_path, {
            "title": art["title"],
            "source": art["source"],
            "url": art["url"],
            "category": art["category"],
            "published_at": pub_at,
            "raw_text": art.get("raw_text", ""),
            "source_grade": art.get("source_grade", "C"),
            "language": art.get("language", "zh"),
        })
        if row_id:
            count += 1
    return count


def _deduplicate(articles):
    """按标题去重"""
    seen = set()
    unique = []
    for a in articles:
        key = a["title"][:80]
        if key not in seen:
            seen.add(key)
            unique.append(a)
    return unique


# ═══════════════════════════════════════════════════════════════════
# AKShare 新闻源
# ═══════════════════════════════════════════════════════════════════

def fetch_akshare_news(db_path):
    """
    使用 AKShare 获取财经新闻:
    - futures_news_shmet: 宏观/商品/能源新闻
    - stock_news_main_cx: 财新网要闻
    - stock_news_em: 东方财富个股新闻（主要指数成分股）
    """
    import akshare as ak

    all_articles = {"stocks": [], "oil": [], "soe": []}
    # 使用 timezone-aware cutoff 比较 SHMET 的时间
    cutoff = datetime.now(timezone(timedelta(hours=8))) - timedelta(hours=LOOKBACK_HOURS)

    # --- 1. 有色金属交易所新闻（含宏观/能源新闻） ---
    try:
        print("  [AKShare] futures_news_shmet ...")
        df = ak.futures_news_shmet()
        for _, row in df.iterrows():
            pub_time = row.get("发布时间", "")
            # SHMET 时间带 Asia/Shanghai 时区
            if hasattr(pub_time, 'tzinfo') and pub_time.tzinfo is None:
                pub_dt = pub_time
            elif isinstance(pub_time, datetime):
                pub_dt = pub_time
            else:
                continue
            if pub_dt < cutoff:
                continue

            content = str(row.get("内容", ""))
            title = content[:100].strip()
            if not title or len(title) < 10:
                continue

            # 匹配分类
            matched = []
            search_text = title + content[:200]
            for cat in ["stocks", "oil", "soe"]:
                if should_include_article(search_text, cat):
                    matched.append(cat)
            if not matched:
                # 通用宏观新闻归入 stocks
                matched = ["stocks"]

            for cat in matched:
                all_articles[cat].append({
                    "title": title,
                    "source": "上海有色网(SHmet)",
                    "url": "",
                    "category": cat,
                    "published_at": _to_naive(pub_dt),
                    "raw_text": content[:2000],
                    "source_grade": "C",
                })
        total = sum(len(v) for v in all_articles.values())
        print(f"    SHMET: {total} 条(分类后)")
    except Exception as e:
        print(f"  [AKShare] futures_news_shmet 失败: {e}")

    # --- 2. 财新网要闻 ---
    try:
        print("  [AKShare] stock_news_main_cx ...")
        df = ak.stock_news_main_cx()
        for _, row in df.iterrows():
            tag = str(row.get("tag", ""))
            summary = str(row.get("summary", ""))
            url = str(row.get("url", ""))
            if not summary or len(summary) < 15:
                continue
            title = summary[:100].strip()
            search_text = tag + " " + summary[:200]
            matched = []
            for cat in ["stocks", "oil", "soe"]:
                if should_include_article(search_text, cat):
                    matched.append(cat)
            if not matched:
                matched = ["stocks"]
            for cat in matched:
                all_articles[cat].append({
                    "title": title,
                    "source": "财新网",
                    "url": url,
                    "category": cat,
                    "published_at": datetime.now(),
                    "raw_text": summary[:2000],
                    "source_grade": "B",
                })
        total = sum(len(v) for v in all_articles.values())
        print(f"    财新: {total} 条(分类后)")
    except Exception as e:
        print(f"  [AKShare] stock_news_main_cx 失败: {e}")

    # --- 3. 东方财富新闻（主要股票代码） ---
    # 用纯数字代码，不加 sh/sz 前缀
    em_codes = {
        "上证指数": "000001",
        "深证成指": "399001",
        "创业板指": "399006",
        "沪深300": "000300",
    }
    for idx_name, code in em_codes.items():
        try:
            print(f"  [AKShare] stock_news_em({idx_name}) ...")
            df = ak.stock_news_em(symbol=code)
            time.sleep(1.5)
            for _, row in df.iterrows():
                title = str(row.get("新闻标题", "")).strip()
                content = str(row.get("新闻内容", ""))
                url = str(row.get("新闻链接", ""))
                source = str(row.get("新闻来源", "东方财富"))
                if not title or len(title) < 5:
                    continue
                if not should_include_article(title, "stocks"):
                    continue
                all_articles["stocks"].append({
                    "title": title,
                    "source": source,
                    "url": url,
                    "category": "stocks",
                    "published_at": datetime.now(),
                    "raw_text": content[:2000] if content else title,
                    "source_grade": "C",
                })
                if len([a for a in all_articles["stocks"] if a["source"] == source]) >= 10:
                    break
        except Exception as e:
            print(f"  [AKShare] stock_news_em({idx_name}) 失败: {e}")

    # 去重 & 入库
    counts = {}
    for cat in all_articles:
        all_articles[cat] = _deduplicate(all_articles[cat])
        # 限制每类最多 50 篇
        all_articles[cat] = all_articles[cat][:50]
        counts[cat] = _save_and_insert(db_path, all_articles[cat])
        print(f"    入库 {cat}: {counts[cat]} 篇")

    return all_articles


# ═══════════════════════════════════════════════════════════════════
# 网页抓取
# ═══════════════════════════════════════════════════════════════════

def fetch_web_page(url):
    """抓取单个网页，提取文本内容"""
    try:
        resp = requests.get(url, timeout=REQUEST_TIMEOUT, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        resp.raise_for_status()
        tree = html.fromstring(resp.content)
        # 尝试提取正文
        for sel in [
            "//div[contains(@class,'article')]//p//text()",
            "//div[contains(@class,'content')]//p//text()",
            "//div[@class='TRS_Editor']//p//text()",
        ]:
            texts = tree.xpath(sel)
            if texts:
                return "\n".join(t.strip() for t in texts if isinstance(t, str) and t.strip())
        texts = tree.xpath("//body//text()")
        return "\n".join(t.strip() for t in texts if isinstance(t, str) and len(t.strip()) > 20)
    except Exception as e:
        print(f"  [WEB] {url} 抓取失败: {e}")
        return ""


def fetch_sasac_news(db_path):
    """抓取国资委官网新闻列表"""
    url = "http://www.sasac.gov.cn/n2588025/n2588139/index.html"
    print(f"  [WEB] 国资委官网: {url}")
    base_url = "http://www.sasac.gov.cn"

    articles = []
    try:
        resp = requests.get(url, timeout=REQUEST_TIMEOUT, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        resp.raise_for_status()
        tree = html.fromstring(resp.content)
        links = tree.xpath('//div[contains(@class,"zsy_conlist")]//a')
        if not links:
            links = tree.xpath('//a[contains(@href,"content.html")]')

        count = 0
        for a in links:
            if count >= MAX_ARTICLES_PER_SOURCE:
                break
            title = (a.text or "").strip()
            href = a.get("href", "")
            if not title or len(title) < 5 or "content.html" not in href:
                continue
            # 处理相对路径
            if href.startswith("../../"):
                href = href.replace("../../", "/")
                full_url = base_url + href
            elif href.startswith("/"):
                full_url = base_url + href
            else:
                full_url = href
            # 尝试获取正文
            content = ""
            try:
                content = fetch_web_page(full_url)
                time.sleep(0.5)
            except Exception:
                pass
            articles.append({
                "title": title,
                "source": "国资委官网",
                "url": full_url,
                "category": "soe",
                "published_at": datetime.now(),
                "raw_text": content[:3000] if content else title,
                "source_grade": "A",
            })
            count += 1
    except Exception as e:
        print(f"  [WEB] 国资委官网抓取失败: {e}")

    for art in articles:
        art["language"] = detect_language(art.get("raw_text", art["title"]))
        insert_article(db_path, {
            "title": art["title"],
            "source": art["source"],
            "url": art["url"],
            "category": art["category"],
            "published_at": art.get("published_at", datetime.now()).isoformat(),
            "raw_text": art.get("raw_text", ""),
            "source_grade": art.get("source_grade", "A"),
            "language": art.get("language", "zh"),
        })
    print(f"    国资委: {len(articles)} 篇入库")
    return articles


def fetch_web_sources(db_path):
    """抓取配置中的所有网页来源"""
    all_articles = []
    for category, sources in WEB_SOURCES.items():
        for source in sources:
            if "sasac.gov.cn" in source["url"]:
                arts = fetch_sasac_news(db_path)
                all_articles.extend(arts)
            else:
                print(f"  [WEB] {source['name']}: {source['url']}")
                text = fetch_web_page(source["url"])
                if text and len(text) > 50:
                    art = {
                        "title": f"{source['name']} — {category}动态",
                        "source": source["name"],
                        "url": source["url"],
                        "category": category,
                        "published_at": datetime.now().isoformat(),
                        "raw_text": text[:5000],
                        "source_grade": source["grade"],
                        "language": detect_language(text),
                    }
                    insert_article(db_path, {
                        "title": art["title"],
                        "source": art["source"],
                        "url": art["url"],
                        "category": art["category"],
                        "published_at": art.get("published_at", datetime.now()).isoformat(),
                        "raw_text": art.get("raw_text", ""),
                        "source_grade": art.get("source_grade", source["grade"]),
                        "language": art.get("language", "zh"),
                    })
                    all_articles.append(art)
            time.sleep(1)
    return all_articles


# ═══════════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════════

def fetch_all_news(db_path):
    """一键抓取所有新闻"""
    print("[fetch_all_news] 开始采集新闻...")
    akshare_articles = fetch_akshare_news(db_path)
    web_articles = fetch_web_sources(db_path)
    result = {
        "stocks": akshare_articles.get("stocks", []),
        "oil": akshare_articles.get("oil", []),
        "soe": akshare_articles.get("soe", []) + [a for a in web_articles if a.get("category") == "soe"],
        "web": web_articles,
    }
    return result
