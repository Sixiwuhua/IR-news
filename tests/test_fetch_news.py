import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from db import init_db
from fetch_news import should_include_article, fetch_all_news, parse_datetime_flexible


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


def test_parse_datetime_rfc2822():
    result = parse_datetime_flexible("Mon, 06 Jun 2026 15:30:00 +0800")
    assert result is not None
    assert "2026" in result


def test_parse_datetime_iso():
    result = parse_datetime_flexible("2026-06-07T15:30:00")
    assert result is not None
    assert "2026" in result


def test_parse_datetime_none():
    result = parse_datetime_flexible(None)
    assert result is not None  # 返回当前时间


class MockFeed:
    """模拟 feedparser 返回值"""
    def __init__(self):
        self.bozo = 0
        self.entries = []
        self.feed = {"title": "测试源"}


class MockEntry:
    """模拟 feedparser 条目"""
    def __init__(self, title, link, published, summary):
        self.title = title
        self.link = link
        self.published = published
        self.summary = summary

    def get(self, key, default=""):
        return getattr(self, key, default) if hasattr(self, key) else default


def test_fetch_all_news_integration(tmp_path):
    """集成测试：验证新闻抓取流程"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)

    # 获取 fetch_news 模块对象，用于 monkeypatch
    fn_mod = sys.modules["fetch_news"]

    def mock_parse(url):
        feed = MockFeed()
        # 根据 URL 给不同的条目
        if "cls" in url.lower():
            feed.entries = [
                MockEntry(
                    title="A股三大指数收跌",
                    link="https://example.com/1",
                    published="Mon, 06 Jun 2026 15:00:00 +0800",
                    summary="上证指数下跌0.8%",
                ),
                MockEntry(
                    title="今日天气预报",
                    link="https://example.com/2",
                    published="Mon, 06 Jun 2026 10:00:00 +0800",
                    summary="晴转多云",
                ),
            ]
        elif "cs.com" in url.lower():
            feed.entries = [
                MockEntry(
                    title="国资委发布央企市值管理新规",
                    link="https://example.com/3",
                    published="Mon, 06 Jun 2026 14:00:00 +0800",
                    summary="央企市值管理九条出台",
                ),
            ]
        return feed

    # 使用直接赋值修补所有依赖
    fn_mod.feedparser.parse = mock_parse
    fn_mod.WEB_SOURCES = {}
    fn_mod.time.sleep = lambda x: None
    fn_mod.LOOKBACK_HOURS = 720

    results = fetch_all_news(db_path)

    # 应入库至少 2 条（1条股市 + 1条央企，天气被过滤）
    total_articles = sum(len(v) for v in results.values())
    assert total_articles >= 2, f"Expected >=2 articles, got {total_articles}"
