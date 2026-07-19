# plati-sales-search

[![Python](https://img.shields.io/badge/Python-≥3.10-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.13x-009688.svg)](https://fastapi.tiangolo.com/)
[![uv](https://img.shields.io/badge/package%20manager-uv-DE5FE9.svg)](https://github.com/astral-sh/uv)
[![License](https://img.shields.io/badge/license-personal%20use-lightgrey.svg)](#license)

本地 **Plati.market 商品搜索** 服务：调用官方公开搜索 API，在**本次抓取样本**内按销量（`numsold`）从高到低排序，提供 **网页 UI** 与 **REST API**。

| | |
|---|---|
| 仓库 | https://github.com/cyforkk/plati-sales-search |
| 本地网页 | http://127.0.0.1:8765/ |
| API 文档 | http://127.0.0.1:8765/docs |

---

## 功能

| 能力 | 说明 |
|------|------|
| 关键词搜索 | `plati.io` / `plati.ru` 公开 `search.ashx`，无需 API Key |
| 销量降序 | 本地按 `numsold` 排序；`top` = 样本内销量最高 |
| 小页并行 | 上游固定 2 条/页并行拉取，减轻大 pagesize 超时 |
| 内存缓存 | 相同查询约 120 秒内命中缓存 |
| Web 界面 | 搜索框 + 销量榜列表 + 样本内最高卡片 |
| OpenAPI | FastAPI 自动 `/docs` |

### 范围说明（必读）

> - `top` / 列表排序只针对**本次请求抓到的商品子集**，**不是**全站全局销量榜。  
> - 增大 `pagesize`、`fetch_pages` 可扩大样本，也会更慢。  
> - 主站 HTML 有 DDoS-Guard，本项目**不爬网页**，只请求公开 JSON 接口。

---

## 架构示意

```text
浏览器 / 调用方
      │
      ▼
 FastAPI  :8765
  ├─ GET /              → 静态搜索页
  ├─ GET /api/search    → 搜索 + 销量降序列表 + top
  └─ GET /api/top       → 仅样本内销量最高
      │
      ▼
 plati_client
  ├─ 小页并行 (chunk=2) + 镜像轮换
  ├─ 剥离 description、解析、去重
  ├─ 销量降序 → 截断
  └─ 内存缓存 (TTL 120s)
      │
      ▼
 plati.io / plati.ru  search.ashx
```

---

## 技术栈

| 项 | 选型 |
|----|------|
| 语言 | Python ≥ 3.10 |
| Web | FastAPI + Uvicorn |
| 校验 / 序列化 | Pydantic v2 |
| 包管理 | [uv](https://github.com/astral-sh/uv) |
| 上游 HTTP | 标准库 `urllib`（`asyncio.to_thread`） |
| 测试 | pytest + `scripts/smoke_test.py` |

---

## 快速开始

### 环境

- Python ≥ 3.10  
- [uv](https://docs.astral.sh/uv/)

### 安装

```bash
git clone https://github.com/cyforkk/plati-sales-search.git
cd plati-sales-search
uv sync
```

### 启动

默认端口 **8765**。

**Windows (PowerShell)** — 先释放端口再启动：

```powershell
$port = 8765
$conns = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
if ($conns) {
  $conns | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object {
    if ($_ -gt 0) { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }
  }
}

uv run uvicorn app.main:app --host 127.0.0.1 --port 8765
```

**macOS / Linux**：

```bash
# 可选：释放 8765
# lsof -ti:8765 | xargs -r kill -9

uv run uvicorn app.main:app --host 127.0.0.1 --port 8765
```

### 验证

| 地址 | 说明 |
|------|------|
| http://127.0.0.1:8765/ | 搜索网页 |
| http://127.0.0.1:8765/docs | Swagger |
| http://127.0.0.1:8765/health | 健康检查 |

```bash
# 单元测试（不访问上游）
uv run pytest

# 冒烟（需服务已启动；避免 Windows curl 中文编码问题）
uv run python scripts/smoke_test.py
```

---

## API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| GET | `/api/search` | 搜索 + 样本内销量降序 + `top` + `items` |
| GET | `/api/top` | 仅 `top`（样本内销量最高） |
| GET | `/api/cheapest` | **已废弃**，HTTP **410** |

### 查询参数（`/api/search`、`/api/top`）

| 参数 | 默认 | 说明 |
|------|------|------|
| `q` | **必填** | 关键词，≥ 3 字符 |
| `pagesize` | `10` | 1–100，越小越快 |
| `pagenum` | `1` | 起始页 |
| `fetch_pages` | `1` | 连续页数 1–5（多页并行） |
| `limit` | `0` | 仅 search：排序后最多返回条数；`0` 不截断 |

### 响应字段（节选）

| 字段 | 说明 |
|------|------|
| `sort` | 固定 `numsold_desc` |
| `scope` | 固定 `fetched_sample`（样本内排序） |
| `top` | 样本内销量最高商品 |
| `items` | 销量降序列表（`/api/top` 无此字段） |
| `cached` | 是否命中内存缓存 |
| `elapsed_ms` | 服务端耗时（毫秒） |
| `total_upstream` | 上游报告的匹配总数（参考） |
| `fetched` | 本次返回条数 |

### 响应示例

```json
{
  "ok": true,
  "query": "grok",
  "currency": "USD",
  "sort": "numsold_desc",
  "scope": "fetched_sample",
  "total_upstream": 153,
  "fetched": 10,
  "cached": false,
  "elapsed_ms": 2100,
  "top": {
    "id": 123,
    "name": "示例商品",
    "name_eng": "Example",
    "url": "https://plati.market/itm/123",
    "price_usd": 9.99,
    "price_rur": 900,
    "numsold": 50000,
    "seller_name": "Seller",
    "seller_rating": 1200.5
  },
  "items": []
}
```

### 调用示例

```bash
# 搜索（浏览器或任意 HTTP 客户端）
curl "http://127.0.0.1:8765/api/search?q=grok&pagesize=10"

# 仅样本内销量最高
curl "http://127.0.0.1:8765/api/top?q=minecraft&pagesize=5"
```

Windows 下带中文关键词时，请用 `scripts/smoke_test.py` 或浏览器，避免 curl 编码问题。

完整字段见 [docs/plati-search-api.md](docs/plati-search-api.md)。

---

## 项目结构

```text
plati-sales-search/
├── app/
│   ├── main.py              # 路由、_run_search、静态首页
│   ├── plati_client.py      # 上游、并行小页、缓存、销量排序
│   ├── models.py            # Pydantic 模型
│   ├── config.py            # 镜像、超时、chunk、缓存 TTL
│   └── static/index.html    # 搜索网页
├── docs/
│   ├── plati-search-api.md  # 接口文档
│   ├── 问题与解决方案.md     # 踩坑与对策
│   └── 实现记录-plati搜索.md
├── tests/                   # pytest
├── scripts/smoke_test.py
├── pyproject.toml
├── uv.lock
└── README.md
```

---

## 文档

| 文档 | 内容 |
|------|------|
| [docs/plati-search-api.md](docs/plati-search-api.md) | 接口与返回 JSON |
| [docs/问题与解决方案.md](docs/问题与解决方案.md) | 问题与解决方案（403、超时、grok 502 等） |
| [docs/实现记录-plati搜索.md](docs/实现记录-plati搜索.md) | 实现结构索引 |

---

## 使用建议

1. **关键词尽量具体**；过宽（如 `steam`）更慢、噪声更大。  
2. 首次慢时可先用 **条数 5**；同一关键词短时间内会走缓存。  
3. 需要更大样本时再提高 `pagesize` / `fetch_pages`，并接受更长等待。  
4. 若频繁 **502**：减小 pagesize、换关键词，并确认本机能访问 `plati.io`（详见问题文档）。

---

## License

代码按本仓库约定使用。商品数据版权归 Plati / 各卖家所有。仅供学习与个人检索辅助，请遵守目标站点服务条款与当地法律法规。
