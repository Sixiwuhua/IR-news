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
    assert row[4] == "stocks"
    assert row[5] == "ashare"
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
