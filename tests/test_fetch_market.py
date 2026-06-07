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

    @staticmethod
    def stock_hk_index_daily(symbol, **kwargs):
        import pandas as pd
        return pd.DataFrame([{
            "date": "2026-06-06",
            "close": 19200.0,
            "pct_chg": 0.3,
            "vol": 1.5e10,
            "high": 19300.0,
            "low": 19100.0,
        }])


class MockYFinanceTicker:
    """模拟 yfinance Ticker"""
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

    @property
    def fast_info(self):
        class FastInfo:
            previous_close = 5800.0
        return FastInfo()


def test_fetch_a_shares_with_mock(tmp_path, monkeypatch):
    """测试 A股采集（mock）"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)

    monkeypatch.setattr("fetch_market.ak", MockAKShare())

    snaps = fetch_a_shares(db_path)
    assert len(snaps) >= 1
    assert snaps[0]["index_name"] in ["上证综指", "深证成指", "创业板指"]
    assert snaps[0]["close_price"] == 3253.0


def test_fetch_us_market_with_mock(tmp_path, monkeypatch):
    """测试美股采集（mock）"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)

    monkeypatch.setattr("fetch_market.yf", type("MockYF", (), {
        "Ticker": MockYFinanceTicker,
    }))

    snaps = fetch_us_market(db_path)
    assert len(snaps) >= 1
    assert snaps[0]["close_price"] == 5823.0


def test_fetch_oil_prices_with_mock(tmp_path, monkeypatch):
    """测试油价采集（mock）"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)

    monkeypatch.setattr("fetch_market.yf", type("MockYF", (), {
        "Ticker": MockYFinanceTicker,
    }))

    snaps = fetch_oil_prices(db_path)
    assert len(snaps) >= 1
    assert snaps[0]["contract"] in ["WTI原油", "布伦特原油"]


def test_fetch_all_market_data_integration(tmp_path, monkeypatch):
    """集成测试：完整采集流程"""
    db_path = str(tmp_path / "test.db")
    init_db(db_path)

    monkeypatch.setattr("fetch_market.ak", MockAKShare())
    monkeypatch.setattr("fetch_market.yf", type("MockYF", (), {
        "Ticker": MockYFinanceTicker,
    }))

    results = fetch_all_market_data(db_path)
    assert "ashare_snaps" in results
    assert "us_snaps" in results
    assert "hk_snaps" in results
    assert "oil_snaps" in results
