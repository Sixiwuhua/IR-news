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
            raw_text TEXT,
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
    # 迁移：旧表可能缺少 raw_text 列
    try:
        conn.execute("ALTER TABLE articles ADD COLUMN raw_text TEXT")
    except sqlite3.OperationalError:
        pass  # 列已存在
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
    """
    try:
        with get_connection(db_path) as conn:
            cursor = conn.execute("""
                INSERT INTO articles (title, source, url, category, sub_category,
                    published_at, raw_text, full_text_path, summary, importance, language,
                    translation, source_grade, confidence, verified_by,
                    data_consistency, verification_note)
                VALUES (:title, :source, :url, :category, :sub_category,
                    :published_at, :raw_text, :full_text_path, :summary, :importance, :language,
                    :translation, :source_grade, :confidence, :verified_by,
                    :data_consistency, :verification_note)
            """, {
                "title": article.get("title", ""),
                "source": article.get("source", ""),
                "url": article.get("url", ""),
                "category": article.get("category", ""),
                "sub_category": article.get("sub_category"),
                "published_at": article.get("published_at"),
                "raw_text": article.get("raw_text"),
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
