# plati-sales-search

本地 **Plati.market 商品搜索** 服务：调用官方公开搜索 API，在**本次抓取样本**内按销量（`numsold`）从高到低排序，并提供网页与 REST 接口。

仓库：https://github.com/cyforkk/plati-sales-search

## 功能特性

- **关键词搜索**：对接 `plati.io` / `plati.ru` 公开 `search.ashx`（无需 API Key）
- **销量降序**：本地按 `numsold` 排序，样本内标出销量最高商品（`top`）
- **小页并行**：上游按 2 条/页并行拉取，降低大 pagesize 超时
- **内存缓存**：相同查询约 120 秒内二次访问几乎瞬时
- **Web 界面**：`http://127.0.0.1:8765/` 可视化搜索
- **OpenAPI**：`http://127.0.0.1:8765/docs`

> **重要**：`top` / 列表排序仅针对**本次请求抓到的商品子集**，不是全站全局销量榜。增大 `pagesize`、`fetch_pages` 可扩大样本。主站 HTML 有 DDoS-Guard，本项目**不爬网页**。

## 技术栈

| 项 | 选型 |
|----|------|
| 语言 | Python ≥ 3.10 |
| Web | FastAPI + Uvicorn |
| 包管理 | [uv](https://github.com/astral-sh/uv) |
| 上游请求 | 标准库 `urllib`（线程池中执行） |

## 快速开始

### 1. 安装依赖

```powershell
git clone https://github.com/cyforkk/plati-sales-search.git
cd plati-sales-search
uv sync
```

### 2. 启动服务

默认端口 **8765**。若端口被占用，先结束占用进程：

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

### 3. 打开页面

| 地址 | 说明 |
|------|------|
| http://127.0.0.1:8765/ | 搜索网页 |
| http://127.0.0.1:8765/docs | Swagger 文档 |
| http://127.0.0.1:8765/health | 健康检查 |

## API 速览

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| GET | `/api/search?q=` | 搜索 + 样本内销量降序 + `top` |
| GET | `/api/top?q=` | 仅返回样本内销量最高一条 |
| GET | `/api/cheapest` | **已废弃**，返回 HTTP 410 |

### `/api/search` 常用参数

| 参数 | 默认 | 说明 |
|------|------|------|
| `q` | 必填 | 关键词，至少 3 个字符 |
| `pagesize` | 10 | 条数 1–100，越小越快 |
| `pagenum` | 1 | 起始页 |
| `fetch_pages` | 1 | 连续拉取页数 1–5 |
| `limit` | 0 | 排序后最多返回条数；0 表示不截断 |

### 响应示例（节选）

```json
{
  "ok": true,
  "query": "grok",
  "sort": "numsold_desc",
  "scope": "fetched_sample",
  "total_upstream": 153,
  "fetched": 10,
  "cached": false,
  "elapsed_ms": 2100,
  "top": {
    "id": 123,
    "name": "...",
    "numsold": 50000,
    "price_usd": 9.99,
    "url": "https://plati.market/itm/123"
  },
  "items": []
}
```

完整字段说明见 [docs/plati-search-api.md](docs/plati-search-api.md)。

### 调用示例

```text
http://127.0.0.1:8765/api/search?q=grok&pagesize=10
http://127.0.0.1:8765/api/top?q=minecraft&pagesize=5
```

## 测试

```powershell
# 单元测试（不依赖上游）
uv run pytest

# 冒烟测试（需服务已启动；避免 Windows curl 中文编码问题）
uv run python scripts/smoke_test.py
```

## 项目结构

```
plati-sales-search/
├── app/
│   ├── main.py              # FastAPI 路由与静态页
│   ├── plati_client.py      # 上游请求、并行小页、缓存、销量排序
│   ├── models.py            # Pydantic 序列化
│   ├── config.py            # 超时、镜像、chunk 等配置
│   └── static/index.html    # 搜索网页
├── docs/
│   ├── plati-search-api.md  # 接口文档
│   ├── 问题与解决方案.md     # 踩坑记录
│   └── 实现记录-plati搜索.md
├── tests/                   # pytest 单元测试
├── scripts/smoke_test.py    # 本地冒烟
├── pyproject.toml
└── uv.lock
```

## 文档

| 文档 | 内容 |
|------|------|
| [docs/plati-search-api.md](docs/plati-search-api.md) | 接口与返回 JSON |
| [docs/问题与解决方案.md](docs/问题与解决方案.md) | 问题与解决方案 |
| [docs/实现记录-plati搜索.md](docs/实现记录-plati搜索.md) | 实现结构与索引 |

## 使用建议

1. 关键词尽量具体，宽泛词（如 `steam`）上游更慢、结果更杂。
2. 首次搜索若慢，可把条数设为 5；相同词短时间内会走缓存。
3. 需要更大样本时再提高 `pagesize` / `fetch_pages`，并接受更长等待。

## License

本项目代码按仓库默认约定使用；数据与商品版权归 Plati / 各卖家所有。仅供学习与个人检索辅助，请遵守目标站点服务条款。
