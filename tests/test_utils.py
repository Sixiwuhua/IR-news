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
