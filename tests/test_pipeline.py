import os
import sys
import json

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


def test_run_data_pipeline(monkeypatch):
    """端到端管线测试（使用 mock）"""
    import tempfile
    import shutil
    tmp_dir = tempfile.mkdtemp()
    data_dir = os.path.join(tmp_dir, "data")
    articles_dir = os.path.join(tmp_dir, "articles")
    index_dir = os.path.join(tmp_dir, "index")
    db_path = os.path.join(data_dir, "irnews.db")

    for d in [data_dir, articles_dir, index_dir]:
        os.makedirs(d, exist_ok=True)

    init_db(db_path)

    # Mock API 调用
    monkeypatch.setattr(
        "pipeline.fetch_all_market_data",
        lambda db: {"ashare_snaps": [], "us_snaps": [], "hk_snaps": [], "oil_snaps": []}
    )
    monkeypatch.setattr(
        "pipeline.fetch_all_news",
        lambda db: {"stocks": [], "oil": [], "soe": [], "web": []}
    )

    # Mock 配置路径
    monkeypatch.setattr("pipeline.DB_PATH", db_path)
    monkeypatch.setattr("pipeline.ARTICLES_DIR", articles_dir)
    monkeypatch.setattr("pipeline.DATA_DIR", data_dir)
    monkeypatch.setattr("pipeline.INDEX_DIR", index_dir)

    result = run_data_pipeline()
    assert result["status"] == "ok"
    assert "market_data" in result
    assert "news_data" in result
    assert "article_counts" in result
    assert os.path.exists(db_path)

    # 清理
    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_run_data_pipeline_json_output(monkeypatch):
    """验证主程序入口输出 JSON"""
    import tempfile
    import shutil
    tmp_dir = tempfile.mkdtemp()
    data_dir = os.path.join(tmp_dir, "data")
    articles_dir = os.path.join(tmp_dir, "articles")
    index_dir = os.path.join(tmp_dir, "index")
    db_path = os.path.join(data_dir, "irnews.db")

    for d in [data_dir, articles_dir, index_dir]:
        os.makedirs(d, exist_ok=True)
    init_db(db_path)

    monkeypatch.setattr("pipeline.fetch_all_market_data", lambda db: {"ashare_snaps": [], "us_snaps": [], "hk_snaps": [], "oil_snaps": []})
    monkeypatch.setattr("pipeline.fetch_all_news", lambda db: {"stocks": [], "oil": [], "soe": [], "web": []})
    monkeypatch.setattr("pipeline.DB_PATH", db_path)
    monkeypatch.setattr("pipeline.ARTICLES_DIR", articles_dir)
    monkeypatch.setattr("pipeline.DATA_DIR", data_dir)
    monkeypatch.setattr("pipeline.INDEX_DIR", index_dir)

    result = run_data_pipeline()

    # 验证可以序列化为 JSON（供 Claude Code 读取）
    json_str = json.dumps(result, ensure_ascii=False, default=str)
    parsed = json.loads(json_str)
    assert parsed["status"] == "ok"

    shutil.rmtree(tmp_dir, ignore_errors=True)
