# IR News 智能信息搜集助手 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个每天早上7:30自动采集金融资讯、AI摘要推送飞书、支持手机交互、本地知识库存储的系统。

**Architecture:** Python 负责数据采集与存储（AKShare/yfinance/feedparser → SQLite + Markdown），Claude Code 负责智能分析（摘要生成、信息校对、用户对话），FastAPI + ngrok 作为飞书回调网关，Windows 任务计划程序统一调度。

**Tech Stack:** Python 3.x, SQLite, FastAPI, AKShare, yfinance, feedparser, requests, lxml, langdetect, 飞书开放平台 Python SDK, ngrok, Windows Task Scheduler

---

## 文件结构总览

```
D:\IR-news\
├── scripts/
│   ├── config.py                # 所有配置（RSS源、关键词、路径、API密钥）
│   ├── db.py                    # 数据库初始化、CRUD 操作
│   ├── fetch_market.py          # 行情数据采集（AKShare + yfinance）
│   ├── fetch_news.py            # 新闻抓取（RSS + 网页）
│   ├── pipeline.py              # 每日采集管线入口
│   └── utils.py                 # 语言检测、文件工具、Markdown 生成
├── feishu_gateway/
│   ├── main.py                  # FastAPI 飞书回调服务
│   └── requirements.txt         # Python 依赖
├── prompts/
│   ├── daily_summary.md         # 每日摘要生成 prompt
│   ├── interaction.md           # 用户交互 prompt
│   ├── verification.md          # 信息校对 prompt
│   └── translation.md           # 翻译 prompt
├── tests/
│   ├── test_db.py
│   ├── test_fetch_market.py
│   ├── test_fetch_news.py
│   ├── test_pipeline.py
│   └── test_utils.py
├── data/
│   └── (irnews.db 自动生成)
├── articles/
│   └── (YYYY-MM-DD/*.md 自动生成)
└── index/
    └── (search_index.json 自动生成)
```

---

### Task 1: 项目初始化和配置

**Files:**
- Create: `D:\IR-news\scripts\config.py`
- Create: `D:\IR-news\feishu_gateway\requirements.txt`

- [ ] **Step 1: 创建配置文件**

```python
# D:\IR-news\scripts\config.py
"""IR News 全局配置"""

import os

# 基础路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
ARTICLES_DIR = os.path.join(BASE_DIR, "articles")
INDEX_DIR = os.path.join(BASE_DIR, "index")
PROMPTS_DIR = os.path.join(BASE_DIR, "prompts")

DB_PATH = os.path.join(DATA_DIR, "irnews.db")

# 飞书配置（通过环境变量注入，不要硬编码）
FEISHU_APP_ID = os.environ.get("FEISHU_APP_ID", "")
FEISHU_APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")
FEISHU_VERIFY_TOKEN = os.environ.get("FEISHU_VERIFY_TOKEN", "")

# Claude API 配置
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# RSS 新闻源
RSS_SOURCES = {
    "stocks": [
        {"name": "财联社", "url": "https://www.cls.cn/rss", "grade": "C"},
        {"name": "华尔街见闻", "url": "https://wallstreetcn.com/rss", "grade": "C"},
        {"name": "东方财富", "url": "https://rss.eastmoney.com", "grade": "C"},
        {"name": "新浪财经", "url": "https://finance.sina.com.cn/rss", "grade": "C"},
    ],
    "oil": [
        {"name": "华尔街见闻", "url": "https://wallstreetcn.com/rss", "grade": "C"},
        {"name": "金十数据", "url": "https://www.jin10.com/rss", "grade": "C"},
    ],
    "soe": [
        {"name": "中国证券报", "url": "https://www.cs.com.cn/rss", "grade": "B"},
        {"name": "第一财经", "url": "https://www.yicai.com/rss", "grade": "C"},
        {"name": "上海证券报", "url": "https://www.cnstock.com/rss", "grade": "B"},
        {"name": "界面新闻", "url": "https://www.jiemian.com/rss", "grade": "C"},
    ],
}

# 网页抓取源
WEB_SOURCES = {
    "soe": [
        {"name": "国资委官网", "url": "http://www.sasac.gov.cn/n2588025/n2588139/index.html", "grade": "A"},
    ],
}

# 来源可信度分级说明
SOURCE_GRADE_DESC = {
    "A": "官方机构（国资委、证监会、央行、交易所公告）",
    "B": "权威媒体（新华社、中国证券报、Bloomberg、Reuters）",
    "C": "商业媒体（财联社、华尔街见闻、第一财经）",
    "D": "自媒体/转载（需额外验证）",
}

# 采集参数
LOOKBACK_HOURS = 24          # 往回采集多少小时
MAX_ARTICLES_PER_SOURCE = 20 # 每个源最多抓取条数
REQUEST_TIMEOUT = 30         # HTTP 请求超时（秒）

# A股指数代码（AKShare）
A_SHARE_INDICES = {
    "上证综指": "sh000001",
    "深证成指": "sz399001",
    "创业板指": "sz399006",
}

# 美股指数代码（yfinance）
US_INDICES = {
    "标普500": "^GSPC",
    "纳斯达克": "^IXIC",
    "道琼斯": "^DJI",
}

# 港股指数代码（AKShare）
HK_INDICES = {
    "恒生指数": "HSI",
}

# 油价代码（yfinance）
OIL_TICKERS = {
    "WTI原油": "CL=F",
    "布伦特原油": "BZ=F",
}

# 目录自动创建
for _d in [DATA_DIR, ARTICLES_DIR, INDEX_DIR]:
    os.makedirs(_d, exist_ok=True)
```

- [ ] **Step 2: 创建 Python 依赖文件**

```
# D:\IR-news\feishu_gateway\requirements.txt
fastapi==0.115.6
uvicorn[standard]==0.34.0
httpx==0.28.1
lxml==5.3.0
feedparser==6.0.11
akshare>=1.16.0
yfinance>=0.2.50
langdetect==1.0.9
lark-oapi>=1.4.0
```

- [ ] **Step 3: 安装依赖**

```bash
cd "D:/IR-news"
pip install -r feishu_gateway/requirements.txt
```

预期输出：所有包成功安装，无报错。

- [ ] **Step 4: 创建 .gitignore**

```
# D:\IR-news\.gitignore
data/irnews.db
articles/
index/
.env
__pycache__/
*.pyc
.superpowers/
```

---

### Task 2: 数据库层

**Files:**
- Create: `D:\IR-news\scripts\db.py`
- Create: `D:\IR-news\tests\test_db.py`

- [ ] **Step 5: 编写数据库测试**

```python
# D:\IR-news\tests\test_db.py
import os
import sys
import pytest
import sqlite3

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from db import init_db, insert_article, insert_market_snapshot, insert_oil_snapshot, get_connection


@pytest.fixture
def test_db(tmp_path):
    """创建临时测试数据库"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    return db_path


def test_init_db_creates_tables(test_db):
    """验证所有表都创建成功"""
    conn = sqlite3.connect(test_db)
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    table_names = [t[0] for t in tables]
    assert "articles" in table_names
    assert "market_snapshots" in table_names
    assert "oil_snapshots" in table_names
    conn.close()


def test_insert_and_query_article(test_db):
    """文章插入和查询"""
    article = {
        "title": "上证指数收跌0.8%",
        "source": "财联社",
        "url": "https://example.com/article1",
        "category": "stocks",
        "sub_category": "ashare",
        "published_at": "2026-06-07 15:30:00",
        "full_text_path": "articles/2026-06-07/股市.md",
        "language": "zh",
        "source_grade": "C",
        "confidence": "high",
    }
    article_id = insert_article(test_db, article)
    assert article_id > 0

    conn = sqlite3.connect(test_db)
    row = conn.execute("SELECT * FROM articles WHERE id = ?", (article_id,)).fetchone()
    assert row[1] == "上证指数收跌0.8%"
    assert row[2] == "财联社"
    assert row[5] == "stocks"
    conn.close()


def test_insert_market_snapshot(test_db):
    """行情快照插入"""
    snap = {
        "market": "ashare",
        "index_name": "上证综指",
        "close_price": 3253.0,
        "change_pct": -0.8,
        "volume": 280000000000,
        "high": 3280.0,
        "low": 3245.0,
        "snapshot_date": "2026-06-07",
    }
    snap_id = insert_market_snapshot(test_db, snap)
    assert snap_id > 0


def test_duplicate_url_skipped(test_db):
    """重复 URL 的文章不应重复插入"""
    article = {
        "title": "测试",
        "source": "测试源",
        "url": "https://example.com/unique-test",
        "category": "stocks",
        "published_at": "2026-06-07 10:00:00",
    }
    id1 = insert_article(test_db, article)
    id2 = insert_article(test_db, article)
    assert id1 > 0
    assert id2 is None  # 重复不插入


def test_get_connection_context_manager(test_db):
    """测试数据库连接上下文管理器"""
    with get_connection(test_db) as conn:
        cursor = conn.execute("SELECT COUNT(*) FROM articles")
        assert cursor.fetchone()[0] >= 0
```

- [ ] **Step 6: 运行测试，确认失败（db.py 尚未创建）**

```bash
cd "D:/IR-news"
python -m pytest tests/test_db.py -v
```

预期输出：`ModuleNotFoundError: No module named 'db'`

- [ ] **Step 7: 实现数据库模块**

```python
# D:\IR-news\scripts\db.py
"""IR News 数据库操作"""

import sqlite3
from contextlib import contextmanager


def init_db(db_path):
    """初始化数据库，创建所有表"""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            source TEXT,
            url TEXT UNIQUE,
            category TEXT NOT NULL,
            sub_category TEXT,
            published_at DATETIME,
            fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            summary TEXT,
            full_text_path TEXT,
            importance INTEGER DEFAULT 3,
            tags TEXT,
            language TEXT DEFAULT 'zh',
            translation TEXT,
            source_grade TEXT,
            confidence TEXT,
            verified_by TEXT,
            data_consistency BOOLEAN,
            verification_note TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS market_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            market TEXT,
            index_name TEXT,
            close_price REAL,
            change_pct REAL,
            volume REAL,
            high REAL,
            low REAL,
            snapshot_date DATE
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS oil_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contract TEXT,
            close_price REAL,
            change_pct REAL,
            snapshot_date DATE
        )
    """)
    # 创建索引加速查询
    conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_category ON articles(category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_confidence ON articles(confidence)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_market_date ON market_snapshots(snapshot_date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_oil_date ON oil_snapshots(snapshot_date)")
    conn.commit()
    conn.close()


@contextmanager
def get_connection(db_path):
    """数据库连接上下文管理器"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def insert_article(db_path, article):
    """
    插入文章，URL重复时跳过返回 None。
    article: dict with keys matching articles table columns.
    返回插入的 article id，或 None。
    """
    try:
        with get_connection(db_path) as conn:
            cursor = conn.execute("""
                INSERT INTO articles (title, source, url, category, sub_category,
                    published_at, full_text_path, summary, importance, language,
                    translation, source_grade, confidence, verified_by,
                    data_consistency, verification_note)
                VALUES (:title, :source, :url, :category, :sub_category,
                    :published_at, :full_text_path, :summary, :importance, :language,
                    :translation, :source_grade, :confidence, :verified_by,
                    :data_consistency, :verification_note)
            """, {
                "title": article.get("title", ""),
                "source": article.get("source", ""),
                "url": article.get("url", ""),
                "category": article.get("category", ""),
                "sub_category": article.get("sub_category"),
                "published_at": article.get("published_at"),
                "full_text_path": article.get("full_text_path"),
                "summary": article.get("summary"),
                "importance": article.get("importance", 3),
                "language": article.get("language", "zh"),
                "translation": article.get("translation"),
                "source_grade": article.get("source_grade"),
                "confidence": article.get("confidence"),
                "verified_by": article.get("verified_by"),
                "data_consistency": article.get("data_consistency"),
                "verification_note": article.get("verification_note"),
            })
            return cursor.lastrowid
    except sqlite3.IntegrityError:
        # URL 重复
        return None


def insert_market_snapshot(db_path, snap):
    """插入行情快照"""
    with get_connection(db_path) as conn:
        cursor = conn.execute("""
            INSERT INTO market_snapshots (market, index_name, close_price,
                change_pct, volume, high, low, snapshot_date)
            VALUES (:market, :index_name, :close_price, :change_pct,
                :volume, :high, :low, :snapshot_date)
        """, snap)
        return cursor.lastrowid


def insert_oil_snapshot(db_path, snap):
    """插入油价快照"""
    with get_connection(db_path) as conn:
        cursor = conn.execute("""
            INSERT INTO oil_snapshots (contract, close_price, change_pct, snapshot_date)
            VALUES (:contract, :close_price, :change_pct, :snapshot_date)
        """, snap)
        return cursor.lastrowid


def get_recent_articles(db_path, hours=24, limit=200):
    """获取最近 N 小时内的文章"""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM articles
            WHERE fetched_at >= datetime('now', :offset)
            ORDER BY published_at DESC
            LIMIT :limit
        """, {"offset": f"-{hours} hours", "limit": limit}).fetchall()
    return [dict(r) for r in rows]


def get_articles_by_category(db_path, category, hours=24):
    """按分类获取文章"""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM articles
            WHERE category = :category
              AND fetched_at >= datetime('now', :offset)
            ORDER BY source_grade, published_at DESC
        """, {"category": category, "offset": f"-{hours} hours"}).fetchall()
    return [dict(r) for r in rows]


def get_articles_for_verification(db_path, hours=24):
    """获取待校对文章（无 confidence 标记的）"""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM articles
            WHERE confidence IS NULL
              AND fetched_at >= datetime('now', :offset)
            ORDER BY source_grade, published_at DESC
        """, {"offset": f"-{hours} hours"}).fetchall()
    return [dict(r) for r in rows]


def update_article_verification(db_path, article_id, **kwargs):
    """更新文章校对信息"""
    allowed = ["confidence", "verified_by", "data_consistency",
               "verification_note", "translation", "source_grade", "summary"]
    updates = {k: v for k, v in kwargs.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k} = :{k}" for k in updates)
    updates["id"] = article_id
    with get_connection(db_path) as conn:
        conn.execute(f"UPDATE articles SET {set_clause} WHERE id = :id", updates)


def search_articles(db_path, keyword, limit=50):
    """按关键词搜索文章标题"""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM articles
            WHERE title LIKE :kw OR summary LIKE :kw
            ORDER BY published_at DESC
            LIMIT :limit
        """, {"kw": f"%{keyword}%", "limit": limit}).fetchall()
    return [dict(r) for r in rows]
```

- [ ] **Step 8: 运行测试，确认通过**

```bash
cd "D:/IR-news"
python -m pytest tests/test_db.py -v
```

预期输出：5 tests passed.

---

### Task 3: 工具函数

**Files:**
- Create: `D:\IR-news\scripts\utils.py`
- Create: `D:\IR-news\tests\test_utils.py`

- [ ] **Step 9: 编写工具函数测试**

```python
# D:\IR-news\tests\test_utils.py
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from utils import detect_language, save_article_markdown, get_date_dir, sanitize_filename


def test_detect_language_chinese():
    assert detect_language("这是一段中文文本") == "zh"


def test_detect_language_english():
    assert detect_language("This is an English text about stock markets") == "en"


def test_detect_language_empty():
    assert detect_language("") == "zh"


def test_sanitize_filename():
    assert sanitize_filename("股市/油价") == "股市油价"
    assert sanitize_filename("test:file") == "testfile"
    assert sanitize_filename("正常文件名") == "正常文件名"


def test_get_date_dir():
    import datetime
    today = datetime.date.today().isoformat()
    assert today in get_date_dir()


def test_save_and_read_article_markdown(tmp_path):
    """保存 Markdown 文件然后验证内容"""
    test_dir = str(tmp_path / "articles" / "2026-06-07")
    os.makedirs(test_dir, exist_ok=True)
    filepath = save_article_markdown(
        base_dir=str(tmp_path / "articles"),
        date_str="2026-06-07",
        category="stocks",
        articles=[
            {
                "title": "上证收跌",
                "source": "财联社",
                "url": "https://example.com/1",
                "summary": "上证指数下跌0.8%",
                "translation": "",
                "source_grade": "C",
                "confidence": "high",
            }
        ]
    )
    assert os.path.exists(filepath)
    content = open(filepath, "r", encoding="utf-8").read()
    assert "上证收跌" in content
    assert "上证指数下跌0.8%" in content
```

- [ ] **Step 10: 运行测试，确认失败**

```bash
cd "D:/IR-news"
python -m pytest tests/test_utils.py -v
```

- [ ] **Step 11: 实现工具函数模块**

```python
# D:\IR-news\scripts\utils.py
"""IR News 工具函数"""

import os
import re
from datetime import date


def detect_language(text):
    """
    检测文本语言。返回 'zh'（中文）或 'en'（英文）等。
    简单策略：中文字符占比超过 15% 则判定为中文。
    """
    if not text or not text.strip():
        return "zh"
    chinese_chars = len(re.findall(r'[一-鿿]', text))
    total_chars = len(text.replace(" ", "").replace("\n", ""))
    if total_chars == 0:
        return "zh"
    return "zh" if chinese_chars / total_chars > 0.15 else "en"


def sanitize_filename(name):
    """去除文件名中的非法字符"""
    return re.sub(r'[<>:"/\\|?*]', '', name)


def get_date_dir():
    """获取今天的日期目录名，如 '2026-06-07'"""
    return date.today().isoformat()


def save_article_markdown(base_dir, date_str, category, articles):
    """
    将文章列表保存为 Markdown 文件。

    Args:
        base_dir: articles 目录根路径
        date_str: 日期字符串，如 "2026-06-07"
        category: 分类，如 "stocks" / "oil" / "soe"
        articles: list of dict, 每个 dict 含 title/source/url/summary/translation/source_grade/confidence

    Returns:
        保存的文件路径
    """
    category_names = {"stocks": "股市", "oil": "油价", "soe": "央企"}
    cat_name = category_names.get(category, category)

    dir_path = os.path.join(base_dir, date_str)
    os.makedirs(dir_path, exist_ok=True)

    filepath = os.path.join(dir_path, f"{cat_name}.md")

    lines = [f"# {cat_name} — {date_str}", "", f"## 中文摘要（AI 生成）", ""]
    for i, art in enumerate(articles, 1):
        conf_icon = {"high": "✅", "medium": "⚠️", "low": "❌"}.get(art.get("confidence"), "❓")
        lines.append(f"{i}. {conf_icon} **{art.get('title', '')}**")
        if art.get("summary"):
            lines.append(f"   {art['summary']}")
        lines.append(f"   — 来源：{art.get('source', '')} [{art.get('source_grade', '?')}级]")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 中文新闻（原文 / 翻译）")
    lines.append("")

    for i, art in enumerate(articles, 1):
        lines.append(f"### {i}. {art.get('source', '')}：{art.get('title', '')}")
        if art.get("translation"):
            lines.append(f"> 翻译：{art['translation']}")
        if art.get("summary"):
            lines.append(f"{art['summary']}")
        lines.append("")
        lines.append(f"来源链接：{art.get('url', '')}")
        lines.append("")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return filepath


def format_market_summary(snapshots):
    """
    将行情快照列表格式化为人类可读的中文摘要。

    Args:
        snapshots: list of dicts（来自 market_snapshots 表）

    Returns:
        str: 如 "上证综指收于 3,253 点，跌 0.8%；深证成指跌 1.2%"
    """
    if not snapshots:
        return "暂无行情数据"

    parts = []
    for s in snapshots:
        direction = "涨" if s["change_pct"] >= 0 else "跌"
        parts.append(
            f"{s['index_name']}收于 {s['close_price']:,.0f} 点，"
            f"{direction} {abs(s['change_pct']):.1f}%"
        )
    return "；".join(parts)
```

- [ ] **Step 12: 运行测试，确认通过**

```bash
cd "D:/IR-news"
python -m pytest tests/test_utils.py -v
```

---

### Task 4: 行情数据采集

**Files:**
- Create: `D:\IR-news\scripts\fetch_market.py`
- Create: `D:\IR-news\tests\test_fetch_market.py`

- [ ] **Step 13: 编写行情采集测试**

```python
# D:\IR-news\tests\test_fetch_market.py
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from db import init_db
from fetch_market import fetch_a_shares, fetch_us_market, fetch_hk_market, fetch_oil_prices, fetch_all_market_data


class MockAKShare:
    """模拟 AKShare 返回值"""
    @staticmethod
    def stock_zh_index_daily(symbol, **kwargs):
        import pandas as pd
        return pd.DataFrame([{
            "date": "2026-06-06",
            "close": 3253.0,
            "pct_chg": -0.8,
            "vol": 2.8e11,
            "high": 3280.0,
            "low": 3245.0,
        }])


class MockYFinance:
    """模拟 yfinance 返回值"""
    class Ticker:
        def __init__(self, symbol):
            self.symbol = symbol
        def history(self, period):
            import pandas as pd
            return pd.DataFrame([{
                "Close": 5823.0,
                "High": 5850.0,
                "Low": 5800.0,
                "Volume": 5e9,
            }])
        def fast_info(self):
            class Info:
                pass
            info = Info()
            info.previous_close = 5800.0
            return info


def test_fetch_all_market_data_integration(tmp_path, monkeypatch):
    """集成测试：使用 mock 数据验证完整采集流程"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)

    # 用 mock 替换真实 API 调用
    monkeypatch.setattr("fetch_market.ak", MockAKShare(), raising=False)
    monkeypatch.setattr("fetch_market.yf", type("MockYF", (), {
        "Ticker": MockYFinance.Ticker,
        "download": lambda *a, **kw: None,
    }), raising=False)

    articles_dir = str(tmp_path / "articles")
    os.makedirs(articles_dir)

    results = fetch_all_market_data(db_path)

    # 验证返回结构
    assert "ashare_snaps" in results
    assert "us_snaps" in results
    assert "oil_snaps" in results
```

- [ ] **Step 14: 运行测试，确认失败**

```bash
cd "D:/IR-news"
python -m pytest tests/test_fetch_market.py -v
```

- [ ] **Step 15: 实现行情数据采集模块**

```python
# D:\IR-news\scripts\fetch_market.py
"""行情数据采集：A股、港股、美股、国际油价"""

import akshare as ak
import yfinance as yf
from datetime import date, timedelta
from db import insert_market_snapshot, insert_oil_snapshot
from config import A_SHARE_INDICES, US_INDICES, HK_INDICES, OIL_TICKERS


def fetch_a_shares(db_path):
    """拉取A股三大指数昨日行情"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for name, symbol in A_SHARE_INDICES.items():
        try:
            df = ak.stock_zh_index_daily(symbol=symbol)
            if df.empty:
                continue
            row = df[df["date"] == yesterday]
            if row.empty:
                row = df.tail(1)  # 取最近交易日
            r = row.iloc[0]
            snap = {
                "market": "ashare",
                "index_name": name,
                "close_price": float(r.get("close", 0)),
                "change_pct": float(r.get("pct_chg", 0)),
                "volume": float(r.get("vol", 0)),
                "high": float(r.get("high", 0)),
                "low": float(r.get("low", 0)),
                "snapshot_date": yesterday,
            }
            insert_market_snapshot(db_path, snap)
            snaps.append(snap)
        except Exception as e:
            print(f"[fetch_a_shares] 拉取 {name} 失败: {e}")

    return snaps


def fetch_hk_market(db_path):
    """拉取港股恒生指数"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for name, symbol in HK_INDICES.items():
        try:
            df = ak.stock_hk_index_daily(symbol=symbol)
            if df.empty:
                continue
            row = df.tail(1)
            r = row.iloc[0]
            snap = {
                "market": "hk",
                "index_name": name,
                "close_price": float(r.get("close", 0)),
                "change_pct": float(r.get("pct_chg", 0)),
                "volume": float(r.get("vol", 0)),
                "high": float(r.get("high", 0)),
                "low": float(r.get("low", 0)),
                "snapshot_date": yesterday,
            }
            insert_market_snapshot(db_path, snap)
            snaps.append(snap)
        except Exception as e:
            print(f"[fetch_hk_market] 拉取 {name} 失败: {e}")

    return snaps


def fetch_us_market(db_path):
    """拉取美股三大指数"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for name, symbol in US_INDICES.items():
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="5d")
            if hist.empty:
                continue
            last = hist.iloc[-1]
            prev = ticker.fast_info.previous_close if hasattr(ticker, 'fast_info') else hist.iloc[-2]["Close"]
            change_pct = ((last["Close"] - prev) / prev) * 100 if prev and prev != 0 else 0
            snap = {
                "market": "us",
                "index_name": name,
                "close_price": float(last["Close"]),
                "change_pct": round(change_pct, 2),
                "volume": float(last.get("Volume", 0)),
                "high": float(last.get("High", 0)),
                "low": float(last.get("Low", 0)),
                "snapshot_date": yesterday,
            }
            insert_market_snapshot(db_path, snap)
            snaps.append(snap)
        except Exception as e:
            print(f"[fetch_us_market] 拉取 {name} 失败: {e}")

    return snaps


def fetch_oil_prices(db_path):
    """拉取国际原油价格"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for name, ticker_symbol in OIL_TICKERS.items():
        try:
            ticker = yf.Ticker(ticker_symbol)
            hist = ticker.history(period="5d")
            if hist.empty:
                continue
            last = hist.iloc[-1]
            prev = hist.iloc[-2]["Close"] if len(hist) > 1 else last["Close"]
            change_pct = ((last["Close"] - prev) / prev) * 100 if prev and prev != 0 else 0
            snap = {
                "contract": name,
                "close_price": float(last["Close"]),
                "change_pct": round(change_pct, 2),
                "snapshot_date": yesterday,
            }
            insert_oil_snapshot(db_path, snap)
            snaps.append(snap)
        except Exception as e:
            print(f"[fetch_oil_prices] 拉取 {name} 失败: {e}")

    return snaps


def fetch_all_market_data(db_path):
    """一键拉取所有行情数据"""
    print("[fetch_all_market_data] 开始采集行情数据...")
    ashare = fetch_a_shares(db_path)
    print(f"  A股: {len(ashare)} 条")
    us = fetch_us_market(db_path)
    print(f"  美股: {len(us)} 条")
    hk = fetch_hk_market(db_path)
    print(f"  港股: {len(hk)} 条")
    oil = fetch_oil_prices(db_path)
    print(f"  油价: {len(oil)} 条")
    return {
        "ashare_snaps": ashare,
        "us_snaps": us,
        "hk_snaps": hk,
        "oil_snaps": oil,
    }
```

- [ ] **Step 16: 运行测试**

```bash
cd "D:/IR-news"
python -m pytest tests/test_fetch_market.py -v
```

---

### Task 5: 新闻抓取

**Files:**
- Create: `D:\IR-news\scripts\fetch_news.py`
- Create: `D:\IR-news\tests\test_fetch_news.py`

- [ ] **Step 17: 编写新闻抓取测试**

```python
# D:\IR-news\tests\test_fetch_news.py
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from db import init_db
from fetch_news import parse_rss_feed, should_include_article, fetch_all_news


def test_should_include_article_stocks_keyword():
    assert should_include_article("A股三大指数全线下跌", "stocks") is True


def test_should_include_article_oil_keyword():
    assert should_include_article("国际油价突破80美元", "oil") is True


def test_should_include_article_soe_keyword():
    assert should_include_article("国资委发布央企市值管理新规", "soe") is True


def test_should_include_article_irrelevant():
    assert should_include_article("今日天气预报", "stocks") is False


def test_should_include_article_empty():
    assert should_include_article("", "stocks") is False


class MockFeedParserEntry:
    """模拟 RSS 条目"""
    def __init__(self, title, link, published):
        self.title = title
        self.link = link
        self.published = published
        self.summary = "测试摘要"
        self.author = "测试作者"


class MockFeed:
    """模拟 feedparser 返回值"""
    def __init__(self):
        self.bozo = 0
        self.entries = []


def test_fetch_all_news_integration(tmp_path, monkeypatch):
    """集成测试：验证新闻抓取流程"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)

    # 模拟所有 RSS 源的返回
    from fetch_news import RSS_SOURCES_DETAIL
    mock_entries = {
        "https://www.cls.cn/rss": [
            MockFeedParserEntry("A股三大指数收跌", "https://example.com/1", "2026-06-07 15:00:00"),
            MockFeedParserEntry("今日天气预报", "https://example.com/2", "2026-06-07 10:00:00"),
        ],
        "https://www.cs.com.cn/rss": [
            MockFeedParserEntry("国资委新规出台", "https://example.com/3", "2026-06-07 14:00:00"),
        ],
    }

    def mock_parse(url):
        feed = MockFeed()
        for entry in mock_entries.get(url, []):
            feed.entries.append(entry)
        return feed

    monkeypatch.setattr("fetch_news.feedparser.parse", mock_parse)

    articles_dir = str(tmp_path / "articles")
    os.makedirs(articles_dir)

    results = fetch_all_news(db_path)

    # 应入库 2 条（1条股市 + 1条央企，天气被过滤）
    assert "stocks" in results
    assert "soe" in results
    total_articles = sum(len(v) for v in results.values())
    assert total_articles >= 2
```

- [ ] **Step 18: 运行测试，确认失败**

```bash
cd "D:/IR-news"
python -m pytest tests/test_fetch_news.py -v
```

- [ ] **Step 19: 实现新闻抓取模块**

```python
# D:\IR-news\scripts\fetch_news.py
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
    # 尝试多种常见格式
    formats = [
        "%a, %d %b %Y %H:%M:%S %z",   # RFC 2822
        "%Y-%m-%dT%H:%M:%S%z",         # ISO 8601
        "%Y-%m-%dT%H:%M:%S",           # ISO without tz
        "%Y-%m-%d %H:%M:%S",           # SQL
        "%Y-%m-%d",                     # date only
    ]
    if isinstance(dt_str, time.struct_time):
        dt_str = time.strftime("%Y-%m-%d %H:%M:%S", dt_str)
    for fmt in formats:
        try:
            return datetime.strptime(str(dt_str), fmt).isoformat()
        except (ValueError, TypeError):
            continue
    return datetime.now().isoformat()


def parse_rss_feed(url, category, lookback_hours):
    """
    解析单个 RSS 源。

    Returns:
        list of dict: 符合条件的文章列表
    """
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

            # 检查是否在规定时间窗口内
            try:
                pub_dt = datetime.fromisoformat(pub_str)
                if pub_dt < cutoff:
                    continue
            except (ValueError, TypeError):
                pass  # 解析失败不跳过

            link = entry.get("link", "")
            summary = entry.get("summary", entry.get("description", ""))
            # 清除 HTML 标签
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
        # 提取所有文本并合并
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
                # 网页抓取的内容作为一条记录
                articles.append({
                    "title": f"{source['name']} — {category}动态",
                    "source": source["name"],
                    "url": source["url"],
                    "category": category,
                    "published_at": datetime.now().isoformat(),
                    "raw_text": text[:5000],
                    "source_grade": source["grade"],
                })
            time.sleep(1)  # 礼貌等待
    return articles


def fetch_all_news(db_path):
    """一键抓取所有新闻"""
    print("[fetch_all_news] 开始采集新闻...")

    all_articles = {}

    # RSS 源
    for category, sources in RSS_SOURCES.items():
        cat_articles = []
        for source in sources:
            print(f"  [RSS] {source['name']}: {source['url']}")
            articles = parse_rss_feed(source["url"], category, LOOKBACK_HOURS)
            cat_articles.extend(articles)
            time.sleep(0.5)  # 避免请求过快

        # 入库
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

    # 网页源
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
```

- [ ] **Step 20: 运行测试**

```bash
cd "D:/IR-news"
python -m pytest tests/test_fetch_news.py -v
```

---

### Task 6: 每日采集管线

**Files:**
- Create: `D:\IR-news\scripts\pipeline.py`
- Create: `D:\IR-news\tests\test_pipeline.py`

- [ ] **Step 21: 编写管线测试**

```python
# D:\IR-news\tests\test_pipeline.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from db import init_db
from pipeline import ensure_directories, run_data_pipeline


def test_ensure_directories(tmp_path):
    """验证目录创建"""
    data_dir = str(tmp_path / "data")
    articles_dir = str(tmp_path / "articles")
    index_dir = str(tmp_path / "index")
    ensure_directories(data_dir, articles_dir, index_dir)
    assert os.path.isdir(data_dir)
    assert os.path.isdir(articles_dir)
    assert os.path.isdir(index_dir)


def test_run_data_pipeline(tmp_path, monkeypatch):
    """端到端管线测试（使用 mock）"""
    data_dir = str(tmp_path / "data")
    articles_dir = str(tmp_path / "articles")
    index_dir = str(tmp_path / "index")
    db_path = os.path.join(data_dir, "irnews.db")

    for d in [data_dir, articles_dir, index_dir]:
        os.makedirs(d, exist_ok=True)

    init_db(db_path)

    # Mock 掉实际 API 调用
    monkeypatch.setattr(
        "pipeline.fetch_all_market_data",
        lambda db: {"ashare_snaps": [], "us_snaps": [], "hk_snaps": [], "oil_snaps": []}
    )
    monkeypatch.setattr(
        "pipeline.fetch_all_news",
        lambda db: {"stocks": [], "oil": [], "soe": [], "web": []}
    )

    # Mock 全局配置路径
    monkeypatch.setattr("pipeline.DB_PATH", db_path)
    monkeypatch.setattr("pipeline.ARTICLES_DIR", articles_dir)
    monkeypatch.setattr("pipeline.DATA_DIR", data_dir)
    monkeypatch.setattr("pipeline.INDEX_DIR", index_dir)

    result = run_data_pipeline()
    assert result["status"] == "ok"
    assert "market_data" in result
    assert "news_data" in result
    assert os.path.exists(db_path)
```

- [ ] **Step 22: 运行测试，确认失败**

```bash
cd "D:/IR-news"
python -m pytest tests/test_pipeline.py -v
```

- [ ] **Step 23: 实现采集管线**

```python
# D:\IR-news\scripts\pipeline.py
"""每日采集管线：依次执行行情采集、新闻抓取、数据存储"""

import os
import sys
import json

from config import DATA_DIR, ARTICLES_DIR, INDEX_DIR, DB_PATH
from db import init_db, get_recent_articles, get_articles_by_category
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
    # 输出 JSON 供 Claude Code 读取
    print("\n--- RESULT_JSON ---")
    print(json.dumps(result, ensure_ascii=False, default=str))
```

- [ ] **Step 24: 运行测试**

```bash
cd "D:/IR-news"
python -m pytest tests/test_pipeline.py -v
```

- [ ] **Step 25: 测试真实运行（手动）**

```bash
cd "D:/IR-news"
python scripts/pipeline.py
```

验证：
- 输出中看到行情数据和新闻抓取的日志
- `data/irnews.db` 文件已生成
- 数据库中可查到文章记录

---

### Task 7: 飞书网关

**Files:**
- Create: `D:\IR-news\feishu_gateway\main.py`

- [ ] **Step 26: 创建飞书 FastAPI 网关**

```python
# D:\IR-news\feishu_gateway\main.py
"""
飞书事件回调网关
接收飞书用户消息和卡片回调 → 写入待处理事件 → Claude Code 异步处理 → 回复
"""

import os
import sys
import json
import hashlib
import subprocess
from datetime import datetime
from pathlib import Path

# 添加 scripts 目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import httpx

from config import FEISHU_APP_ID, FEISHU_APP_SECRET, BASE_DIR, DATA_DIR

app = FastAPI(title="IR News Feishu Gateway")

# 待处理事件目录
EVENTS_DIR = os.path.join(DATA_DIR, "pending_events")
os.makedirs(EVENTS_DIR, exist_ok=True)

# 飞书 access token 缓存
_token_cache = {"token": "", "expires_at": 0}


async def get_tenant_access_token():
    """获取飞书 tenant_access_token"""
    now = datetime.now().timestamp()
    if _token_cache["token"] and now < _token_cache["expires_at"]:
        return _token_cache["token"]

    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json={
            "app_id": FEISHU_APP_ID,
            "app_secret": FEISHU_APP_SECRET,
        })
        data = resp.json()
        if data.get("code") != 0:
            raise Exception(f"获取飞书 token 失败: {data}")

        _token_cache["token"] = data["tenant_access_token"]
        _token_cache["expires_at"] = now + data.get("expire", 7200) - 300
        return _token_cache["token"]


async def reply_message(open_id, msg_type, content):
    """回复用户消息"""
    token = await get_tenant_access_token()
    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    params = {"receive_id_type": "open_id"}
    body = {
        "receive_id": open_id,
        "msg_type": msg_type,
        "content": json.dumps(content),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            url, params=params, json=body,
            headers={"Authorization": f"Bearer {token}"}
        )
        return resp.json()


@app.get("/webhook")
async def webhook_verify(request: Request):
    """飞书事件订阅 URL 验证（首次配置时）"""
    params = request.query_params
    challenge = params.get("challenge", "")
    return JSONResponse({"challenge": challenge})


@app.post("/webhook")
async def webhook_event(request: Request):
    """处理飞书事件回调"""
    body = await request.json()
    event_type = body.get("header", {}).get("event_type", "")

    # 验证 token 通过（简化处理）
    # 生产环境需完整验证签名

    event = body.get("event", {})
    print(f"[webhook] 收到事件: {event_type}")

    if event_type == "im.message.receive_v1":
        # 用户发送消息
        msg_content = event.get("message", {}).get("content", "{}")
        try:
            content_obj = json.loads(msg_content)
            user_text = content_obj.get("text", "")
        except json.JSONDecodeError:
            user_text = msg_content

        sender_id = event.get("sender", {}).get("sender_id", {}).get("open_id", "")

        # 保存待处理事件
        event_file = os.path.join(EVENTS_DIR, f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json")
        with open(event_file, "w", encoding="utf-8") as f:
            json.dump({
                "type": "message",
                "sender_id": sender_id,
                "text": user_text,
                "raw_event": event,
                "received_at": datetime.now().isoformat(),
            }, f, ensure_ascii=False)

        print(f"[webhook] 保存事件: {event_file}")
        # 返回 200 告知飞书已收到（不阻塞等待处理）
        return JSONResponse({})

    elif event_type == "card.action.trigger":
        # 卡片按钮点击
        action_value = event.get("action", {}).get("value", {})
        sender_id = event.get("operator", {}).get("operator_id", {}).get("open_id", "")

        event_file = os.path.join(EVENTS_DIR, f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json")
        with open(event_file, "w", encoding="utf-8") as f:
            json.dump({
                "type": "card_action",
                "sender_id": sender_id,
                "action": action_value,
                "raw_event": event,
                "received_at": datetime.now().isoformat(),
            }, f, ensure_ascii=False)

        print(f"[webhook] 卡片事件: {event_file}")
        return JSONResponse({})

    return JSONResponse({})


@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.now().isoformat()}


@app.get("/pending")
async def list_pending():
    """列出待处理事件（供 Claude Code 轮询）"""
    events = []
    for fname in sorted(os.listdir(EVENTS_DIR)):
        if fname.endswith(".json"):
            fpath = os.path.join(EVENTS_DIR, fname)
            with open(fpath, "r", encoding="utf-8") as f:
                events.append(json.load(f))
    return {"count": len(events), "events": events}


@app.post("/process")
async def mark_processed(request: Request):
    """标记事件已处理"""
    body = await request.json()
    filename = body.get("filename", "")
    fpath = os.path.join(EVENTS_DIR, filename)
    if os.path.exists(fpath):
        os.remove(fpath)
        return {"status": "removed"}
    return {"status": "not_found"}


if __name__ == "__main__":
    import uvicorn
    print("启动 IR News 飞书网关...")
    uvicorn.run(app, host="127.0.0.1", port=8765)
```

- [ ] **Step 27: 启动网关验证基本功能**

```bash
cd "D:/IR-news"
python feishu_gateway/main.py
```

打开浏览器访问 `http://127.0.0.1:8765/health`，预期返回 `{"status": "ok", ...}`。
然后 `Ctrl+C` 停止。

---

### Task 8: Claude Code 集成 Prompts

**Files:**
- Create: `D:\IR-news\prompts\daily_summary.md`
- Create: `D:\IR-news\prompts\interaction.md`
- Create: `D:\IR-news\prompts\verification.md`
- Create: `D:\IR-news\prompts\translation.md`

- [ ] **Step 28: 创建每日摘要 prompt**

```markdown
# D:\IR-news\prompts\daily_summary.md

## 角色
你是一个专业金融资讯助手 IR News。你的用户只关注三个领域：全球股市、国际油价、央企市值管理。

## 任务
根据今天采集到的行情数据和新闻，生成一份中文每日摘要，并通过飞书推送给用户。

## 输入来源
- 数据库 `{db_path}` 中的 `market_snapshots`、`oil_snapshots`、`articles` 表
- 行情数据是客观数值，新闻文本是解读素材

## 输出要求

### 语言
- **全部使用中文**，包括市场名称、术语
- 行情数据用中文标签：「标普500收于 5,823 点，上涨 0.8%」

### 结构
生成一条飞书卡片消息，包含：

1. **标题**：「📊 每日资讯摘要 YYYY-MM-DD」

2. **📈 全球股市**（每个市场 1-2 句）
   - A股：三大指数涨跌 + 关键变动原因
   - 美股：三大指数涨跌 + 关键变动原因
   - 港股：恒生指数涨跌 + 关键变动原因

3. **🛢️ 国际油价**（1-2 句）
   - WTI/布伦特价格 + 变动原因

4. **🏢 央企市值管理**（2-3 条要点）
   - 最新政策、重要公告、市场动态

5. **置信度标注**（必须）
   - ✅ 多源确认的信息
   - ⚠️ 单一信源的信息（标注来源）
   - ❌ 不放入摘要

### 写作风格
- 简洁、专业、有信息量
- 每条信息必须可追溯到原文 URL
- 不做无依据的推测，不带个人观点
- 「可能」「或许」「预计」必须注明来源

### 飞书卡片格式
```json
{
  "msg_type": "interactive",
  "card": {
    "header": {
      "title": {"tag": "plain_text", "content": "📊 每日资讯摘要 2026-06-07"},
      "template": "blue"
    },
    "elements": [
      {"tag": "div", "text": {"tag": "lark_md", "content": "## 📈 全球股市\n..."}},
      {"tag": "action", "actions": [
        {"tag": "button", "text": {"tag": "plain_text", "content": "📖 查看股市详情"}, "value": {"action": "detail_stocks"}},
        {"tag": "button", "text": {"tag": "plain_text", "content": "🛢️ 查看油价详情"}, "value": {"action": "detail_oil"}},
        {"tag": "button", "text": {"tag": "plain_text", "content": "🏢 查看央企详情"}, "value": {"action": "detail_soe"}},
        {"tag": "button", "text": {"tag": "plain_text", "content": "🔍 搜索更多"}, "value": {"action": "search"}}
      ]}
    ]
  }
}
```

## 执行步骤
1. 运行 `python scripts/pipeline.py` 采集最新数据（如果尚未运行）
2. 使用 Python 读取 `{db_path}` 中的相关数据
3. 生成上述格式的摘要内容
4. 调用飞书 API 发送卡片消息
5. 将摘要内容存入 `articles/{date}/{分类}.md`
```

- [ ] **Step 29: 创建信息校对 prompt**

```markdown
# D:\IR-news\prompts\verification.md

## 角色
你是 IR News 的信息校对员。你的任务是验证采集到的新闻是否可靠。

## 校对流程

### 1. 来源分级
对每篇文章，标记其来源等级：
- **A级**：国资委官网、证监会、央行、交易所公告 → 直接通过
- **B级**：新华社、中国证券报、Bloomberg、Reuters → 直接通过
- **C级**：财联社、华尔街见闻、第一财经、Yahoo Finance → 需交叉验证
- **D级**：自媒体/转载/论坛 → 不采用

### 2. 多源交叉验证
对于同一事件，检查是否有 ≥2 个独立来源报道：
- ≥2 个独立来源 → confidence = "high" ✅
- 仅 1 个来源但 A/B 级 → confidence = "medium" ⚠️
- 仅 1 个 C 级来源 → confidence = "low" ⚠️，标注「待确认」
- 仅 D 级来源 → 不进入摘要 ❌

### 3. 数据一致性检查
如果文章声称「A股大跌/油价飙升」，检查行情数据：
- 对比 market_snapshots / oil_snapshots 中的实际涨跌幅
- 一致 → data_consistency = true
- 矛盾 → data_consistency = false，标注「与行情数据不符」

### 4. 更新数据库
对每篇文章执行 UPDATE：
```sql
UPDATE articles SET
    source_grade = ?,
    confidence = ?,
    verified_by = ?,
    data_consistency = ?,
    verification_note = ?
WHERE id = ?;
```

## 输出
生成校对报告，列出：
- 通过校对的文章数
- 降级的文章及原因
- 被排除的文章及原因
```

- [ ] **Step 30: 创建翻译 prompt**

```markdown
# D:\IR-news\prompts\translation.md

## 任务
将非中文的新闻内容翻译为中文。

## 要求
1. 保留所有金融术语的准确性
   - "Federal Reserve" → "美联储"
   - "OPEC+" → "OPEC+"
   - "bull market" → "牛市"
2. 保留原始数据和数字的精确性
3. 如果原文包含歧义表述，保留原文的模糊性，不要自行澄清
4. 翻译后标注 `[auto-translated]`

## 输出格式
```
原文（EN）：
{原文内容}

中文翻译：
{翻译内容}
```
```

- [ ] **Step 31: 创建交互对话 prompt**

```markdown
# D:\IR-news\prompts\interaction.md

## 角色
你是 IR News 助手，通过飞书与用户对话。用户是一个关注金融市场的专业人士。

## 对话原则

### 语言
- 全程使用中文
- 专业术语可附英文原词

### 信息准绳
- 优先查本地知识库（SQLite 数据库 + Markdown 文件）
- 其次搜索权威来源（先 B 级及以上，再 C 级）
- 不做无依据的推测
- 不确定的信息明确标注「待确认」
- 每条引用附带来源 URL 和时间

### 交互流程

1. **用户点击卡片按钮**（如「查看股市详情」）
   - 从数据库中查出该分类的所有文章
   - 按置信度从高到低排列
   - 生成详细但不冗长的回复（3-5 段）
   - 末尾提供可继续追问的方向

2. **用户自由提问**（如「上周美联储说了什么」）
   - 理解意图 → 搜索知识库 → 生成回复
   - 如果知识库中无相关内容，明确告知并建议搜索方向
   - 如有需要，可触发额外网络搜索

3. **用户要求补充搜索**
   - 使用 WebSearch 工具搜索最新信息
   - 对搜索结果同样进行信息校对
   - 搜索结果自动存入知识库

### 回复格式
- Markdown 格式（飞书卡片支持）
- 要点序号化
- 置信度标注
```

---

### Task 9: Claude Code 每日工作流

**Files:**
- Create: `D:\IR-news\claude_daily_task.md`

- [ ] **Step 32: 创建 Claude Code 每日任务指令**

```markdown
# D:\IR-news\claude_daily_task.md

# 每日信息采集任务

你现在以 IR News 助手的身份执行每日 7:30 的信息采集任务。

## 执行步骤

### 1. 数据采集
```bash
cd "D:/IR-news"
python scripts/pipeline.py
```
检查输出，确认采集成功。重点关注 `article_counts` 数据。

### 2. 翻译处理
读取数据库中 `language != 'zh'` 且 `translation IS NULL` 的文章。
参考 `prompts/translation.md` 对每篇进行翻译。
翻译结果通过 Python 脚本更新到数据库中。

### 3. 信息校对
读取数据库中 `confidence IS NULL` 的文章。
参考 `prompts/verification.md` 进行校对。
更新数据库中的 `confidence`、`source_grade`、`verified_by`、`data_consistency` 字段。

### 4. 生成摘要
参考 `prompts/daily_summary.md` 生成当日摘要。

### 5. 推送飞书
使用飞书 API 发送卡片消息到用户。

### 6. 保存归档
将摘要内容写入 `articles/{date}/{分类}.md`。

## 容错
- 如果某个数据源失败，继续处理其他源，在摘要中注明缺失项
- 如果飞书推送失败，将消息内容保存到文件，等待手动重试
- 所有错误记录到 `data/errors.log`
```

---

### Task 10: 端到端测试与调度配置

- [ ] **Step 33: 端到端手动测试**

```bash
# 1. 确认网关运行
cd "D:/IR-news"
start /B python feishu_gateway/main.py

# 2. 确认网关健康
curl http://127.0.0.1:8765/health

# 3. 执行一次完整采集
python scripts/pipeline.py

# 4. 检查数据库
python -c "import sqlite3; conn=sqlite3.connect('data/irnews.db'); print(conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0], 'articles'); print(conn.execute('SELECT COUNT(*) FROM market_snapshots').fetchone()[0], 'market snapshots')"
```

预期：输出合理的文章数和行情快照数。

- [ ] **Step 34: 配置 Windows 任务计划程序**

使用 PowerShell 创建每日 7:30 的定时任务：

```powershell
$action = New-ScheduledTaskAction -Execute "claude" -Argument '-p "读取 D:/IR-news/claude_daily_task.md，按步骤执行每日信息采集任务"'
$trigger = New-ScheduledTaskTrigger -Daily -At 7:30AM
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "IR-News-Daily" -Action $action -Trigger $trigger -Settings $settings -Description "IR News 每日信息采集"
```

- [ ] **Step 35: 配置 ngrok 内网穿透**

```bash
# 启动 ngrok（假设已安装并配置）
ngrok http 8765 --log=stdout > ngrok.log 2>&1 &
```

获取生成的公网 URL，配置到飞书开放平台的事件回调地址：
`https://xxxx.ngrok-free.app/webhook`

- [ ] **Step 36: 飞书开放平台配置清单**

1. 在 [飞书开放平台](https://open.feishu.cn/) 创建企业自建应用
2. 开启机器人能力
3. 权限配置：
   - `im:message:send` — 发送消息
   - `im:message:read` — 读取消息
   - `im:chat:read` — 读取会话信息
4. 事件订阅：
   - `im.message.receive_v1` — 接收消息
   - `card.action.trigger` — 卡片回调
5. 回调地址：ngrok 公网地址 + `/webhook`
6. 设置环境变量：
   ```bash
   export FEISHU_APP_ID="cli_xxx"
   export FEISHU_APP_SECRET="xxx"
   ```

---

## 自检清单

- [ ] Spec 覆盖：每个 spec 章节都有对应的实现任务
  - 一、项目概述 → Task 1 配置
  - 二、架构设计 → Task 6 管线 + Task 7 网关 + Task 9 工作流
  - 三、每日流程 → Task 9 + Task 10
  - 四、语言策略 → Task 3 工具 + Task 8 翻译 prompt
  - 五、信息校对 → Task 8 校对 prompt
  - 六、数据层 → Task 2 数据库 + Task 4 行情 + Task 5 新闻
  - 七、飞书交互 → Task 7 网关 + Task 8 摘要/交互 prompt
  - 八、部署 → Task 10 调度配置
- [ ] 无占位符：所有步骤都有具体代码或命令
- [ ] 类型一致：所有函数签名、接口名称前后一致
- [ ] 文件路径全部使用绝对路径或相对于项目根目录
