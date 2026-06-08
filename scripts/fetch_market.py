"""行情数据采集：A股、港股、美股、国际油价"""

import time
import os
import akshare as ak
from datetime import date, timedelta
from db import insert_market_snapshot, insert_oil_snapshot
from config import A_SHARE_INDICES, US_INDICES, HK_INDICES, OIL_TICKERS

# 彻底禁用代理（国内数据源 push2.eastmoney.com 等走代理会失败）
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"
for _env_var in list(os.environ.keys()):
    if "proxy" in _env_var.lower():
        os.environ.pop(_env_var, None)


# 美股指数对应的新浪 symbol 映射
US_INDEX_SINA_MAP = {
    "标普500": ".INX",
    "纳斯达克": ".IXIC",
    "道琼斯": ".DJI",
}

# 原油对应的外盘期货 symbol
OIL_FOREIGN_MAP = {
    "WTI原油": "CL",
    "布伦特原油": "OIL",
}


def fetch_a_shares(db_path):
    """拉取A股三大指数昨日行情（AKShare）"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for name, symbol in A_SHARE_INDICES.items():
        try:
            df = ak.stock_zh_index_daily(symbol=symbol)
            if df.empty:
                continue
            # 返回列: ['date', 'open', 'high', 'low', 'close', 'volume']
            # 注意: 没有 pct_chg 列，需要自己计算涨跌幅
            mask = df["date"] == yesterday
            if mask.any():
                idx = df[mask].index[0]
            else:
                idx = df.index[-1]
            row = df.loc[idx]
            # 计算涨跌幅
            if idx > 0:
                prev_close = df.loc[idx - 1, "close"]
                change_pct = ((row["close"] - prev_close) / prev_close) * 100 if prev_close != 0 else 0
            else:
                change_pct = 0
            snap = {
                "market": "ashare",
                "index_name": name,
                "close_price": float(row["close"]),
                "change_pct": round(change_pct, 2),
                "volume": float(row.get("volume", 0)),
                "high": float(row.get("high", 0)),
                "low": float(row.get("low", 0)),
                "snapshot_date": str(row.get("date", yesterday)),
            }
            insert_market_snapshot(db_path, snap)
            snaps.append(snap)
        except Exception as e:
            print(f"[fetch_a_shares] 拉取 {name} 失败: {e}")

    return snaps


def fetch_hk_market(db_path):
    """拉取港股恒生指数（AKShare 新浪数据源，避免东方财富代理问题）"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for name, symbol in HK_INDICES.items():
        try:
            df = ak.stock_hk_index_daily_sina(symbol=symbol)
            if df.empty:
                continue
            # 返回列: ['date', 'open', 'high', 'low', 'close', 'volume', 'amount']
            # 同样没有 pct_chg，需要自己计算
            mask = df["date"] == yesterday
            if mask.any():
                idx = df[mask].index[0]
            else:
                idx = df.index[-1]
            row = df.loc[idx]
            if idx > 0:
                prev_close = df.loc[idx - 1, "close"]
                change_pct = ((row["close"] - prev_close) / prev_close) * 100 if prev_close != 0 else 0
            else:
                change_pct = 0
            snap = {
                "market": "hk",
                "index_name": name,
                "close_price": float(row["close"]),
                "change_pct": round(change_pct, 2),
                "volume": float(row.get("volume", 0)),
                "high": float(row.get("high", 0)),
                "low": float(row.get("low", 0)),
                "snapshot_date": str(row.get("date", yesterday)),
            }
            insert_market_snapshot(db_path, snap)
            snaps.append(snap)
        except Exception as e:
            print(f"[fetch_hk_market] 拉取 {name} 失败: {e}")

    return snaps


def fetch_us_market(db_path):
    """拉取美股三大指数（AKShare 新浪数据源）"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    from config import US_INDICES as US_NAMES
    for name in US_NAMES:
        sina_sym = US_INDEX_SINA_MAP.get(name)
        if not sina_sym:
            continue
        try:
            df = ak.index_us_stock_sina(symbol=sina_sym)
            if df.empty:
                continue
            # 返回列: ['date', 'open', 'high', 'low', 'close', 'volume', 'amount']
            mask = df["date"] == yesterday
            if mask.any():
                idx = df[mask].index[0]
            else:
                idx = df.index[-1]
            row = df.loc[idx]
            if idx > 0:
                prev_close = df.loc[idx - 1, "close"]
                change_pct = ((row["close"] - prev_close) / prev_close) * 100 if prev_close != 0 else 0
            else:
                change_pct = 0
            snap = {
                "market": "us",
                "index_name": name,
                "close_price": float(row["close"]),
                "change_pct": round(change_pct, 2),
                "volume": float(row.get("volume", 0)),
                "high": float(row.get("high", 0)),
                "low": float(row.get("low", 0)),
                "snapshot_date": str(row.get("date", yesterday)),
            }
            insert_market_snapshot(db_path, snap)
            snaps.append(snap)
            time.sleep(1)  # 请求间隔
        except Exception as e:
            print(f"[fetch_us_market] 拉取 {name} 失败: {e}")

    return snaps


def fetch_oil_prices(db_path):
    """拉取国际原油价格（AKShare 外盘期货实时行情）"""
    snaps = []
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    for name, symbol in OIL_FOREIGN_MAP.items():
        try:
            df = ak.futures_foreign_commodity_realtime(symbol=symbol)
            if df.empty:
                continue
            row = df.iloc[0]
            # 列: ['名称', '最新价', '人民币标价', '涨跌幅', ...]
            change_pct_str = str(row.get("涨跌幅", "0")).replace("%", "").replace("+", "")
            try:
                change_pct = float(change_pct_str)
            except (ValueError, TypeError):
                change_pct = 0
            snap = {
                "contract": name,
                "close_price": float(row.get("最新价", 0)),
                "change_pct": change_pct,
                "snapshot_date": str(row.get("日期", yesterday)),
            }
            insert_oil_snapshot(db_path, snap)
            snaps.append(snap)
            time.sleep(1)  # 请求间隔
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
