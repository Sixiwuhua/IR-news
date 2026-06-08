"""IR News 全局配置"""

import os

# 基础路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
ARTICLES_DIR = os.path.join(BASE_DIR, "articles")
INDEX_DIR = os.path.join(BASE_DIR, "index")
PROMPTS_DIR = os.path.join(BASE_DIR, "prompts")

DB_PATH = os.path.join(DATA_DIR, "irnews.db")

# ---- 加载 .env 文件 ----
def _load_dotenv():
    """加载项目根目录的 .env 文件（简单解析，兼容 bash 环境变量传递失败的情况）"""
    env_file = os.path.join(BASE_DIR, ".env")
    if os.path.exists(env_file):
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val

_load_dotenv()

# 飞书配置（环境变量优先，.env 文件兜底）
FEISHU_APP_ID = os.environ.get("FEISHU_APP_ID", "")
FEISHU_APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")
FEISHU_VERIFY_TOKEN = os.environ.get("FEISHU_VERIFY_TOKEN", "")

# Claude API 配置
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# ═══════════════════════════════════════════════════════════════════
# 新闻源配置
# 注：原 RSS 源（财联社、华尔街见闻、东方财富、新浪财经等）已全部失效 (404/403)
# 现改用 AKShare 新闻函数 + 网页直接抓取
# ═══════════════════════════════════════════════════════════════════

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
    "C": "商业媒体（财联社、华尔街见闻、第一财经、东方财富）",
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
