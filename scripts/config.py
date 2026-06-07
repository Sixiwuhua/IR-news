"""IR News 全局配置"""

import os

# 基础路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
ARTICLES_DIR = os.path.join(BASE_DIR, "articles")
INDEX_DIR = os.path.join(BASE_DIR, "index")
PROMPTS_DIR = os.path.join(BASE_DIR, "prompts")

DB_PATH = os.path.join(DATA_DIR, "irnews.db")

# 飞书配置（通过环境变量注入）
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
LOOKBACK_HOURS = 24
MAX_ARTICLES_PER_SOURCE = 20
REQUEST_TIMEOUT = 30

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
