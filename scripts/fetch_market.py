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
            # 查找昨日数据，如果没有则取最近交易日
            mask = df["date"] == yesterday
            if mask.any():
                row = df[mask].iloc[0]
            else:
                row = df.tail(1).iloc[0]
            snap = {
                "market": "ashare",
                "index_name": name,
                "close_price": float(row.get("close", 0)),
                "change_pct": float(row.get("pct_chg", 0)),
                "volume": float(row.get("vol", 0)),
                "high": float(row.get("high", 0)),
                "low": float(row.get("low", 0)),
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
            row = df.tail(1).iloc[0]
            snap = {
                "market": "hk",
                "index_name": name,
                "close_price": float(row.get("close", 0)),
                "change_pct": float(row.get("pct_chg", 0)),
                "volume": float(row.get("vol", 0)),
                "high": float(row.get("high", 0)),
                "low": float(row.get("low", 0)),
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
            try:
                prev = ticker.fast_info.previous_close
            except Exception:
                prev = hist.iloc[-2]["Close"] if len(hist) > 1 else last["Close"]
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
