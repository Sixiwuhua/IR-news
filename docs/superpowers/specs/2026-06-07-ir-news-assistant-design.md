# IR News — 智能信息搜集助手 设计文档

> 版本：v1.0 | 日期：2026-06-07

## 一、项目概述

每天早上 7:30 自动采集过去 24 小时的金融资讯，AI 生成摘要后通过飞书推送到手机。用户可在飞书中与 AI 交互，深入追问、补充搜索。所有内容自动存入本地知识库，支持日后检索。

### 核心关注领域

1. **全球主要股市及变动原因** — A股（上证/深证/创业板）、美股（标普/纳斯达克/道指）、港股（恒生指数）
2. **国际油价及变动原因** — WTI/布伦特原油期货
3. **中国央企控股上市公司市值管理** — 政策、公告、市场动态

---

## 二、架构设计

### 方案：Claude Code 大脑 + Python 数据管道（混合架构 C）

```
┌─────────────────────────────────────────────────┐
│              定时调度层                           │
│     Windows 任务计划程序 / 每天 7:30             │
└───────────────────┬─────────────────────────────┘
                    ▼
┌─────────────────────────────────────────────────┐
│             Claude Code（智能大脑）               │
│  • 读取采集数据   • 生成摘要   • 推送飞书卡片     │
│  • 处理用户追问   • 搜索补充   • 知识库归档       │
└───────────────────┬─────────────────────────────┘
                    ▼
┌─────────────────────────────────────────────────┐
│              Python 数据管道                      │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐         │
│  │ AKShare  │ │ yfinance │ │ feedparser│        │
│  │ A股/港股  │ │ 美股/油价 │ │ RSS 新闻  │         │
│  └──────────┘ └──────────┘ └──────────┘         │
│                    ▼                            │
│            ┌────────────────┐                   │
│            │  SQLite + .md  │                   │
│            │  本地知识库     │                   │
│            └────────────────┘                   │
└───────────────────┬─────────────────────────────┘
                    ▲
┌─────────────────────────────────────────────────┐
│           FastAPI + ngrok（飞书网关）             │
│  • 接收飞书事件回调   • 触发 Claude 处理          │
│  • 内网穿透暴露公网地址                           │
└─────────────────────────────────────────────────┘
                    ▲
                    │ 飞书开放平台 API
                    ▼
            ┌──────────────┐
            │  手机飞书 App  │
            └──────────────┘
```

### 核心设计原则

- **Claude 做决策，Python 做执行**：所有需要理解和判断的环节由 Claude Code（Claude API）完成，Python 仅负责数据采集和存储
- **数据不出本地**：所有数据存储在本地电脑，飞书仅作为消息通道
- **自然语言驱动**：调整摘要风格、过滤规则等通过飞书对话完成，无需改代码
- **中文优先**：所有面向用户的摘要、对话、分析统一使用中文；原始新闻保留原文并附中文翻译
- **信息校对**：多源交叉验证，对来源可信度分级，不确定信息必须标注，杜绝假新闻和幻觉

---

## 三、每日流程

### 采集阶段（7:30-7:55）

| 时间 | 步骤 | 负责 | 耗时 |
|------|------|------|------|
| 7:30 | 行情数据拉取（AKShare + yfinance） | Python 脚本 | ~5s |
| 7:31 | RSS 新闻抓取（财联社、华尔街见闻等） | Python 脚本 | ~10s |
| 7:32 | 网页抓取（国资委官网、中国证券报等） | Python 脚本 | ~20s |
| 7:33 | 数据入库，按日期分类存储 | Python 脚本 | ~3s |
| 7:34 | 翻译处理：非中文内容生成中文翻译 | Claude API | ~20s |
| 7:38 | 启动 Claude Code，读取数据生成摘要 | Claude Code | ~30s |
| 7:45 | 信息校对：多源交叉验证，置信度评估 | Claude Code | ~30s |
| 7:52 | 组装飞书卡片消息并推送 | Claude Code | ~5s |
| 7:53 | 完成，等待用户交互 | — | — |

### 用户交互阶段（全天）

```
用户飞书发消息
  → 飞书开放平台回调
  → ngrok 转发到本地
  → FastAPI 接收，写入待处理队列
  → Claude Code 启动处理
  → 可能需要：查本地知识库 / 网络搜索 / 补充采集
  → 回复用户
  → 新内容自动存入知识库
```

### 归档阶段（每周日）

```
Claude Code 生成本周摘要归档
  → 按主题汇总一周内容
  → 存入 tags/ 目录
  → 同步更新索引
```

---

## 四、语言策略

### 原则：中文是唯一面向用户的语言

| 环节 | 语言策略 |
|------|----------|
| **飞书卡片标题和摘要** | 始终中文 |
| **交互对话** | 始终中文 |
| **搜索和分析** | 始终中文 |
| **行情数据** | 中文标签（「标普500收于 5,823 点，+0.8%」） |

### 原始新闻的处理

```
英文/Bloomberg → 保留原文 + 附完整中文翻译
中文/财联社   → 直接保留原文

知识库存储格式：
  股市.md
  ├── ## 中文摘要（AI 生成）
  ├── ## 中文新闻（原文 / 翻译）
  │   ├── 财联社：xxx（原文中文）
  │   └── Bloomberg：xxx（英文原文 + 中文翻译）
  └── ## 来源链接
```

### 翻译处理

- 采集阶段自动检测语言，非中文内容调用 Claude API 翻译
- 翻译结果与原文一并存入 Markdown 文件
- 翻译质量标记：`auto-translated`，用户可随时要求修正

---

## 五、信息校对与去幻觉

### 校对机制

```
采集到的每篇文章
        │
        ▼
  ┌──────────────────┐
  │ 来源可信度分级     │
  │ A级：官方机构      │  国资委官网、证监会、央行、交易所公告
  │ B级：权威媒体      │  新华社、中国证券报、Bloomberg、Reuters
  │ C级：商业媒体      │  财联社、华尔街见闻、第一财经、Yahoo Finance
  │ D级：自媒体/转载   │  需额外验证，默认不进入摘要
  └──────────────────┘
        │
        ▼
  ┌──────────────────┐
  │ 多源交叉验证       │
  │ 同一事件 ≥2个独立来源 │ → 高置信度 ✅
  │ 仅1个来源但A/B级    │ → 中等置信度 ⚠️ 标注「单一信源」
  │ 仅1个C级来源       │ → 低置信度 ⚠️ 标注「待确认」，不主动推送
  │ D级来源           │ → 不采用 ❌
  └──────────────────┘
        │
        ▼
  ┌──────────────────┐
  │ 与行情数据比对     │
  │ 「A股大跌」← 查上证实际涨跌幅是否匹配 → 一致 ✅ / 矛盾 ❌
  │ 「油价飙升」← 查 WTI 实际变动是否匹配 → 一致 ✅ / 矛盾 ❌
  └──────────────────┘
```

### 摘要中的置信度标识

每日推送摘要中，每条信息必须标注置信度：

```
📈 全球股市
✅ 纳指再创新高，AI芯片推动科技股走强
   └─ Bloomberg + Reuters + 华尔街见闻 三方确认，数据匹配
⚠️ 传闻XX公司被立案调查（单一信源：财联社，待官方确认）
```

### 幻觉防护

- Claude 生成摘要时，**每条引用必须关联原文 URL 或数据来源**
- 不允许凭空推断：「可能」「或许」「预计」类表述必须有来源依据
- 如果某条信息无法通过多源验证，Claude 必须在推送中明确标注「信息待确认」
- 用户追问时，优先搜索本地已校对数据，其次搜索权威来源，不做无依据推测

### 数据库补充字段

```sql
ALTER TABLE articles ADD COLUMN language TEXT DEFAULT 'zh';       -- 原文语言
ALTER TABLE articles ADD COLUMN translation TEXT;                -- 中文翻译（如有）
ALTER TABLE articles ADD COLUMN source_grade TEXT;               -- A/B/C/D
ALTER TABLE articles ADD COLUMN confidence TEXT;                 -- 'high'/'medium'/'low'
ALTER TABLE articles ADD COLUMN verified_by TEXT;                -- 交叉验证来源 ID 列表
ALTER TABLE articles ADD COLUMN data_consistency BOOLEAN;        -- 与行情数据是否一致
ALTER TABLE articles ADD COLUMN verification_note TEXT;          -- 校对备注
```

---

## 六、数据层设计

### 数据源

#### 行情数据
| 数据 | 来源 | 接口 |
|------|------|------|
| A股三大指数 | AKShare | `stock_zh_index_daily` |
| 港股恒生指数 | AKShare | `stock_hk_index_daily` |
| 美股三大指数 | yfinance | `yf.download()` |
| WTI 原油 | yfinance | ticker `CL=F` |
| 布伦特原油 | yfinance | ticker `BZ=F` |

#### 新闻文本
| 分类 | 来源 | 方式 |
|------|------|------|
| 股市快讯 | 财联社、华尔街见闻、东方财富 | RSS / 网页 |
| 股市深度 | 新浪财经 | RSS |
| 油价分析 | 华尔街见闻·大宗商品、金十数据 | RSS / 网页 |
| 央企政策 | 国资委官网 (sasac.gov.cn) | 网页抓取 |
| 央企动态 | 中国证券报、第一财经、界面新闻 | RSS / 网页 |
| 央企研究 | 上海证券报 | RSS |

### 数据库结构

```sql
-- 文章表
CREATE TABLE articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    source TEXT,
    url TEXT UNIQUE,
    category TEXT NOT NULL,          -- 'stocks' / 'oil' / 'soe'
    sub_category TEXT,               -- 'ashare' / 'us' / 'hk' / 'wti' / 'policy' 等
    published_at DATETIME,
    fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    summary TEXT,                    -- AI 生成的摘要（始终中文）
    full_text_path TEXT,             -- 对应 .md 文件路径
    importance INTEGER DEFAULT 3,    -- 1-5 重要程度
    tags TEXT,                       -- JSON 数组
    -- 语言与翻译
    language TEXT DEFAULT 'zh',      -- 原文语言代码
    translation TEXT,                -- 中文翻译（非中文内容必填）
    -- 信息校对
    source_grade TEXT,               -- A/B/C/D 来源可信度分级
    confidence TEXT,                 -- 'high'/'medium'/'low'
    verified_by TEXT,                -- 交叉验证来源 ID 列表（JSON）
    data_consistency BOOLEAN,        -- 与行情数据是否一致
    verification_note TEXT           -- 校对备注
);

-- 行情快照表
CREATE TABLE market_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    market TEXT,                  -- 'ashare' / 'us' / 'hk'
    index_name TEXT,              -- '上证综指' / 'S&P 500' 等
    close_price REAL,
    change_pct REAL,
    volume REAL,
    high REAL,
    low REAL,
    snapshot_date DATE
);

-- 油价快照表
CREATE TABLE oil_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contract TEXT,                -- 'WTI' / 'Brent'
    close_price REAL,
    change_pct REAL,
    snapshot_date DATE
);
```

### 文件组织

```
D:\IR-news\
├── data/
│   └── irnews.db                # SQLite 数据库
├── articles/
│   ├── YYYY-MM-DD/
│   │   ├── 股市.md
│   │   ├── 油价.md
│   │   └── 央企.md
│   └── tags/
│       ├── 地产板块.md           # 跨日主题聚合
│       └── AI芯片.md
├── index/
│   └── search_index.json        # 关键词倒排索引
├── scripts/
│   ├── fetch_market.py          # 行情数据采集
│   ├── fetch_news.py            # 新闻抓取
│   └── config.py                # RSS 源、关键词、数据源配置
└── feishu_gateway/
    ├── main.py                  # FastAPI 飞书回调服务
    └── requirements.txt
```

---

## 七、飞书交互设计

### 每日摘要卡片

使用飞书卡片消息（Card Message），包含：
- **标题**：日期 + 概要标题
- **三大板块摘要**：股市（A股/美股/港股各一行）、油价、央企动态
- **交互按钮**：「查看股市详情」「查看油价详情」「查看央企详情」「搜索更多…」

### 交互流程

1. **按钮触发**：点击卡片按钮 → 飞书回调 → Claude 生成详细回复
2. **自由对话**：直接发消息 → Claude 理解意图 → 搜索/分析 → 回复
3. **知识沉淀**：每次对话生成的新内容自动存入知识库

### 飞书配置

- 应用类型：企业自建应用（应用机器人）
- 订阅事件：`im.message.receive_v1`（接收消息）、`card.action.trigger`（卡片回调）
- 权限：发送消息、读取用户信息、上传文件

---

## 八、部署方案

### 环境
- 操作系统：Windows 11
- 运行环境：Python 3.x + Node.js（Claude Code CLI）
- 数据存储：本地磁盘 `D:\IR-news\`

### 常驻服务

| 服务 | 职责 | 启动方式 |
|------|------|----------|
| FastAPI (feishu_gateway) | 接收飞书事件回调 | 开机自启 |
| ngrok | 内网穿透，暴露 FastAPI 端口 | 开机自启 |
| 任务计划程序 | 每天 7:30 触发 Claude Code | Windows 内置 |

### 配置要点

- 飞书回调 URL → ngrok 公网地址 + `/webhook`
- 任务计划程序条件：仅在交流电源时运行（保护笔记本电池）
- ngrok 配置固定域名（付费方案）或使用 frp 自建穿透

---

## 九、技术选型

| 组件 | 选型 | 说明 |
|------|------|------|
| 智能引擎 | Claude Code CLI / Claude API | 摘要生成、对话、搜索分析 |
| 数据采集 | Python | AKShare, yfinance, feedparser, requests |
| Web 框架 | FastAPI | 飞书事件回调网关 |
| 数据库 | SQLite | 零配置，单文件，够用 |
| 全文存储 | Markdown | 人类可读，ripgrep 可搜 |
| 内网穿透 | ngrok / frp | 暴露本地服务到公网 |
| 飞书 SDK | 飞书开放平台 Python SDK | 消息发送、事件处理 |
| 调度 | Windows Task Scheduler | 系统内置 |

---

## 十、扩展规划

以下能力不在首版实现，但在架构上预留扩展空间：

- **语义搜索**：引入 ChromaDB + embedding，支持自然语言检索
- **更多数据源**：配置文件驱动，新增 RSS 源/API 只需加配置
- **多端通知**：除飞书外，可扩展 Telegram/邮件等渠道
- **数据可视化**：Web 仪表盘展示股市/油价趋势

---

## 十一、待确认项

- [ ] 具体 RSS 源 URL（财联社、华尔街见闻等）需在实现阶段逐一验证可用性
- [ ] 国资委官网网页抓取策略需测试（是否有反爬）
- [ ] ngrok 固定域名方案 vs frp 自建方案的成本对比
- [ ] 飞书开放平台开发者账号注册及审核流程
